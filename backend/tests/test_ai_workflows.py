import json
import logging
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.ai.services import answer_service, question_service
from app.schemas.evaluation import (
    AnswerEvaluationDraft,
    AnswerEvaluationRequest,
    CriterionAssessmentDraft,
)


CRITERIA = ["Explain hashing", "Describe collisions", "Discuss complexity"]


class MockStructuredLLM:
    def __init__(self, result: Any = None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.prompt = ""
        self.invocation_index = 0

    def invoke(self, prompt: str) -> Any:
        self.prompt = prompt
        if self.error is not None:
            raise self.error
        if isinstance(self.result, list):
            result = self.result[self.invocation_index]
            self.invocation_index += 1
            return result
        if (
            isinstance(self.result, dict)
            and isinstance(self.result.get("criterionAssessments"), list)
        ):
            result = self.result.copy()
            assessments = self.result["criterionAssessments"]
            requested_criterion = (
                prompt.split("SUPPLIED EVALUATION CRITERIA:\n", 1)[1]
                .splitlines()[0]
                .removeprefix(" - ")
            )
            matching = [
                item
                for item in assessments
                if item["criterion"].casefold() == requested_criterion.casefold()
            ]
            if not matching and self.invocation_index < len(assessments):
                matching = [assessments[self.invocation_index]]
            result["criterionAssessments"] = matching
            self.invocation_index += 1
            return result
        return self.result


class MockChatModel:
    def __init__(self, structured):
        self.structured = structured
        self.structured_output_options = None

    def with_structured_output(self, *_args, **_kwargs):
        self.structured_output_options = _kwargs
        return self.structured


def assessment(criterion, status, evidence="", rationale="Substantive rationale."):
    return {
        "criterion": criterion,
        "status": status,
        "evidence": evidence,
        "rationale": rationale,
    }


def draft(assessments, **changes):
    value = {
        "technicalAccuracy": 8,
        "clarity": 9,
        "depth": 7,
        "criterionAssessments": assessments,
        "feedback": "This model feedback is replaced by assessment-derived feedback.",
        "suggestedFollowUp": "How would you test the design?",
        "suggestedFollowUpCriteria": ["Test coverage"],
    }
    value.update(changes)
    return value


def run_evaluation(monkeypatch, response, candidate_answer, criteria=CRITERIA):
    structured = MockStructuredLLM(result=response)
    monkeypatch.setattr(
        answer_service,
        "get_chat_model",
        lambda: MockChatModel(structured),
    )
    result = answer_service.evaluate_answer(
        question="Explain a hash map.",
        candidate_answer=candidate_answer,
        target_role="Software Engineer",
        difficulty="INTERMEDIATE",
        evaluation_criteria=criteria,
    )
    return result, structured


def test_strong_evaluation_calculates_scores_and_uses_validated_strengths(monkeypatch):
    answer = (
        "A hash function maps keys to buckets. "
        "Separate chaining stores colliding keys in a list. "
        "Lookup is O(1) on average."
    )
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment("Explain hashing", "COVERED", "maps keys to buckets"),
                assessment("Describe collisions", "COVERED", "stores colliding keys"),
                assessment("Discuss complexity", "COVERED", "O(1) on average"),
            ]
        ),
        answer,
    )
    assert result.completeness == 10
    assert result.overallScore == 8.6
    assert result.strengths == CRITERIA
    assert result.missingConcepts == []


def test_partial_missing_and_fabricated_evidence_are_safe(monkeypatch):
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment("Explain hashing", "COVERED", "fabricated hash detail"),
                assessment("Describe collisions", "PARTIALLY_COVERED", "handles collisions"),
                assessment("Discuss complexity", "MISSING"),
            ]
        ),
        "The map handles COLLISIONS\nusing buckets.",
    )
    assert [item.status for item in result.criterionAssessments] == [
        "MISSING",
        "PARTIALLY_COVERED",
        "MISSING",
    ]
    assert result.completeness == 1.67
    assert result.strengths == []
    assert result.missingConcepts == ["Explain hashing", "Discuss complexity"]
    assert "partially addressed" in result.feedback


def test_invented_and_duplicate_criteria_cannot_replace_input_criteria(monkeypatch):
    criteria = ["Explain hashing", "Discuss complexity"]
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment("Explain hashing", "COVERED", "hash function"),
                assessment("Explain hashing", "COVERED", "hash function"),
                assessment("Discuss thread safety", "COVERED", "thread-safe"),
            ]
        ),
        "A hash function maps the key.",
        criteria,
    )
    assert result.evaluationStatus == "FAILED"
    assert result.criterionAssessments == []


def test_empty_draft_assessments_fail_without_retaining_dimension_scores(monkeypatch):
    result, _ = run_evaluation(
        monkeypatch,
        draft([], technicalAccuracy=10, clarity=10, depth=10),
        "A detailed answer.",
        ["Explain the concept"],
    )
    assert result.evaluationStatus == "FAILED"
    assert result.overallScore is None
    assert result.technicalAccuracy is None
    assert result.criterionAssessments == []
    assert result.strengths == []
    assert result.missingConcepts == []
    assert "unverified" in result.feedback


def test_llm_exception_returns_unverified_failure(monkeypatch):
    structured = MockStructuredLLM(error=RuntimeError("model unavailable"))
    monkeypatch.setattr(
        answer_service,
        "get_chat_model",
        lambda: MockChatModel(structured),
    )
    result = answer_service.evaluate_answer(
        "Question",
        "Candidate answer",
        "Engineer",
        "INTERMEDIATE",
        ["Criterion"],
    )
    assert result.evaluationStatus == "FAILED"
    assert result.technicalAccuracy is None
    assert result.criterionAssessments == []
    assert result.missingConcepts == []


def test_empty_and_duplicate_evaluation_criteria_are_rejected():
    with pytest.raises(ValidationError):
        AnswerEvaluationRequest(
            question="Question",
            candidateAnswer="Answer",
            targetRole="Engineer",
            difficulty="INTERMEDIATE",
            evaluationCriteria=[],
        )
    with pytest.raises(ValidationError):
        AnswerEvaluationRequest(
            question="Question",
            candidateAnswer="Answer",
            targetRole="Engineer",
            difficulty="INTERMEDIATE",
            evaluationCriteria=["Criterion", " criterion "],
        )


def test_evaluation_draft_requires_evidence(monkeypatch):
    with pytest.raises(ValidationError):
        AnswerEvaluationDraft.model_validate(
            draft(
                [
                    {
                        "criterion": "Explain hashing",
                        "status": "COVERED",
                    }
                ]
            )
        )


def test_prompt_distinguishes_semantic_rationale_from_quote_validation(monkeypatch):
    result, mock = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment("Explain hashing", "PARTIALLY_COVERED", "hash function"),
                assessment("Describe collisions", "MISSING"),
                assessment("Discuss complexity", "MISSING"),
            ]
        ),
        "It uses a hash function.",
    )
    assert result.evaluationStatus == "COMPLETED"
    assert "Do not treat keywords or verbatim phrases alone as proof" in mock.prompt
    assert "one contiguous" in mock.prompt
    assert "Assess the one supplied criterion independently" in mock.prompt
    assert "Never infer that" in mock.prompt
    assert "evidence: REQUIRED for COVERED and PARTIALLY_COVERED" in mock.prompt


def test_javascript_example_criteria_require_actual_code(monkeypatch):
    criteria = [
        "Understanding of synchronous vs asynchronous execution.",
        "Ability to distinguish between synchronous and asynchronous functions.",
        "Example of a synchronous function.",
        "Example of an asynchronous function using callbacks or Promises.",
    ]
    answer = (
        "A synchronous function executes sequentially and blocks further "
        "execution until it completes, while an asynchronous function allows "
        "the program to continue running other code while waiting for a task "
        "to finish. Synchronous execution is simpler and suitable for quick "
        "operations, whereas asynchronous execution is ideal for I/O operations "
        "such as API calls, database access, and file handling because it "
        "improves responsiveness and performance."
    )
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(
                    criteria[0],
                    "COVERED",
                    "A synchronous function executes sequentially and blocks further execution",
                ),
                assessment(
                    criteria[1],
                    "COVERED",
                    "while an asynchronous function allows the program to continue running other code",
                ),
                assessment(
                    criteria[2],
                    "COVERED",
                    "A synchronous function executes sequentially and blocks further execution",
                ),
                assessment(
                    criteria[3],
                    "COVERED",
                    "an asynchronous function allows the program to continue running other code",
                ),
            ]
        ),
        answer,
        criteria,
    )

    assert [item.status for item in result.criterionAssessments] == [
        "COVERED",
        "COVERED",
        "MISSING",
        "MISSING",
    ]
    assert result.completeness == 5.0
    assert result.overallScore == 7.1


def test_function_code_example_is_accepted_when_present(monkeypatch):
    answer = "function add(a, b) { return a + b; }"
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(
                    "Example of a synchronous function",
                    "COVERED",
                    answer,
                )
            ]
        ),
        answer,
        ["Example of a synchronous function"],
    )

    assert result.criterionAssessments[0].status == "COVERED"
    assert result.criterionAssessments[0].evidence == answer.removesuffix("; }")


def test_singleton_factory_comparison_and_scenarios_do_not_require_code(
    monkeypatch,
):
    criteria = [
        "Understanding of Singleton and Factory patterns.",
        "Ability to differentiate between the two patterns.",
        "Scenarios where each pattern is more appropriate.",
        "Code examples demonstrating Singleton and Factory patterns.",
    ]
    answer = (
        "Singleton is used when exactly one shared instance of a class should "
        "exist throughout the application, such as a logger or configuration "
        "manager. Factory is used when the application needs to create different "
        "types of objects dynamically while hiding the creation logic from "
        "clients. Singleton controls how many objects exist, whereas Factory "
        "controls how objects are created."
    )
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(
                    "Explain the difference between a Singleton and a Factory design pattern.",
                    "COVERED",
                    "Singleton is used when exactly one shared instance of a class should exist",
                ),
                assessment(
                    criteria[1],
                    "COVERED",
                    "Singleton controls how many objects exist, whereas Factory controls how objects are created",
                ),
                assessment(
                    criteria[2],
                    "COVERED",
                    "such as a logger or configuration manager",
                ),
                assessment(criteria[3], "MISSING"),
            ]
        ),
        answer,
        criteria,
    )

    assert [item.status for item in result.criterionAssessments] == [
        "COVERED",
        "COVERED",
        "COVERED",
        "MISSING",
    ]
    assert result.completeness == 7.5
    assert result.overallScore == 7.85


def test_single_criterion_request_maps_model_label_drift_to_canonical_criterion(
    monkeypatch,
):
    criterion = "Understanding of Singleton and Factory patterns."
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(
                    "Explain the difference between Singleton and Factory.",
                    "COVERED",
                    "Singleton controls how many objects exist",
                )
            ]
        ),
        "Singleton controls how many objects exist.",
        [criterion],
    )

    assert result.criterionAssessments[0].criterion == criterion
    assert result.criterionAssessments[0].status == "COVERED"


def test_omitted_evidence_is_downgraded_for_only_its_criterion(monkeypatch):
    criteria = ["Explain hashing", "Describe collisions"]
    response = draft(
        [
            assessment("Explain hashing", "COVERED", "hash function"),
            assessment("Describe collisions", "COVERED", "separate chains"),
        ]
    )
    del response["criterionAssessments"][0]["evidence"]
    structured = MockStructuredLLM(
        result=[
            {
                "parsed": None,
                "raw": SimpleNamespace(
                    content=json.dumps({
                        **response,
                        "criterionAssessments": [
                            response["criterionAssessments"][0]
                        ],
                    })
                ),
                "parsing_error": ValueError("evidence was omitted"),
            },
            {
                "parsed": None,
                "raw": SimpleNamespace(
                    content=json.dumps({
                        **response,
                        "criterionAssessments": [
                            assessment(
                                "Describe collisions",
                                "COVERED",
                                "Separate chains handle collisions",
                            )
                        ],
                    })
                ),
                "parsing_error": ValueError("evidence omitted on prior criterion"),
            },
        ]
    )
    monkeypatch.setattr(
        answer_service,
        "get_chat_model",
        lambda: MockChatModel(structured),
    )

    result = answer_service.evaluate_answer(
        question="Explain hash maps.",
        candidate_answer="A hash function maps keys. Separate chains handle collisions.",
        target_role="Software Engineer",
        difficulty="INTERMEDIATE",
        evaluation_criteria=criteria,
    )

    assert [item.status for item in result.criterionAssessments] == [
        "MISSING",
        "COVERED",
    ]
    assert result.criterionAssessments[0].evidence == ""
    assert (
        result.criterionAssessments[1].evidence
        == "Separate chains handle collisions"
    )
    assert result.completeness == 5.0


def test_malformed_raw_structured_response_returns_failed_evaluation(monkeypatch):
    structured = MockStructuredLLM(
        result={
            "parsed": None,
            "raw": SimpleNamespace(content="not valid JSON"),
            "parsing_error": ValueError("invalid JSON"),
        }
    )
    monkeypatch.setattr(
        answer_service,
        "get_chat_model",
        lambda: MockChatModel(structured),
    )

    result = answer_service.evaluate_answer(
        "Question",
        "Candidate answer",
        "Engineer",
        "INTERMEDIATE",
        ["Criterion"],
    )

    assert result.evaluationStatus == "FAILED"
    assert result.criterionAssessments == []
    assert result.completeness is None


@pytest.mark.parametrize(
    "payload",
    [
        {
            "technicalAccuracy": 8,
            "clarity": 8,
            "depth": 8,
            "criterionAssessments": [
                assessment("Explain hashing", "PARTIAL", "hash function")
            ],
        },
        {
            "technicalAccuracy": 8,
            "clarity": 8,
            "depth": 8,
            "criterionAssessments": [
                {
                    **assessment("Explain hashing", "COVERED", "hash function"),
                    "candidateAnswer": "unexpected extra content",
                }
            ],
        },
    ],
    ids=["invalid-enum", "extra-field"],
)
def test_invalid_or_extra_structured_fields_fail_closed(monkeypatch, payload):
    structured = MockStructuredLLM(
        result={
            "parsed": None,
            "raw": SimpleNamespace(content=json.dumps(payload)),
            "parsing_error": ValueError("invalid structured model output"),
        }
    )
    monkeypatch.setattr(
        answer_service,
        "get_chat_model",
        lambda: MockChatModel(structured),
    )

    result = answer_service.evaluate_answer(
        "Explain hashing.",
        "A hash function maps keys.",
        "Engineer",
        "INTERMEDIATE",
        ["Explain hashing"],
    )

    assert result.evaluationStatus == "FAILED"
    assert result.criterionAssessments == []
    assert result.completeness is None


def test_shared_ollama_client_uses_configured_model_and_bounded_options(
    monkeypatch,
):
    from app.ai import llm
    from app.core.config import Settings

    llm.get_chat_model.cache_clear()
    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: Settings(
            llm_provider="ollama",
            ollama_model="gpt-oss:20b",
            ollama_base_url="http://localhost:11434",
            ollama_timeout_seconds=120,
        ),
    )
    try:
        model = llm.get_chat_model()
    finally:
        llm.get_chat_model.cache_clear()

    assert model.model == "gpt-oss:20b"
    assert model.temperature == 0
    assert model.num_ctx == 4096
    assert model.num_predict == 1024
    assert model.client_kwargs["timeout"] == 120


def test_gemini_provider_uses_explicit_secret_model_and_timeout(monkeypatch):
    from app.ai import llm
    from app.core.config import Settings

    captured = {}

    def fake_gemini_model(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(llm, "ChatGoogleGenerativeAI", fake_gemini_model)
    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: Settings(
            llm_provider="gemini",
            gemini_api_key="test-key-never-logged",
            gemini_model="gemini-3.5-flash-lite",
            gemini_timeout_seconds=90,
        ),
    )
    llm.get_chat_model.cache_clear()
    try:
        model = llm.get_chat_model()
    finally:
        llm.get_chat_model.cache_clear()

    assert model is not None
    assert captured == {
        "model": "gemini-3.5-flash-lite",
        "api_key": "test-key-never-logged",
        "temperature": 0,
        "timeout": 90,
        "max_retries": 0,
    }


def test_gemini_provider_requires_api_key_without_logging_it(monkeypatch, caplog):
    from app.ai import llm
    from app.core.config import Settings

    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: Settings(llm_provider="gemini", gemini_api_key=""),
    )
    llm.get_chat_model.cache_clear()
    try:
        with pytest.raises(llm.LLMConfigurationError, match="GEMINI_API_KEY"):
            llm.get_chat_model()
    finally:
        llm.get_chat_model.cache_clear()

    assert "test-key" not in caplog.text


def test_transient_provider_failures_retry_with_a_bounded_attempt_count(monkeypatch):
    from app.ai import llm

    class TemporaryServerError(Exception):
        code = 503

    class SometimesUnavailable:
        def __init__(self):
            self.calls = 0

        def invoke(self, _prompt):
            self.calls += 1
            if self.calls < 3:
                raise TemporaryServerError("temporary")
            return "success"

    runnable = SometimesUnavailable()
    monkeypatch.setattr(llm.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(llm.random, "uniform", lambda _start, _stop: 0)

    assert llm.invoke_with_retry(runnable, "prompt") == "success"
    assert runnable.calls == 3


@pytest.mark.parametrize(
    ("error", "expected_error", "expected_calls"),
    [
        (
            type("QuotaError", (Exception,), {"code": 429, "message": "quota exceeded"})(
                "quota exceeded"
            ),
            "LLMRateLimitError",
            1,
        ),
        (
            type("AuthenticationError", (Exception,), {"code": 401})("unauthorized"),
            "LLMAuthenticationError",
            1,
        ),
        (httpx.ReadTimeout("timeout"), "LLMTimeoutError", 3),
    ],
)
def test_provider_failures_are_classified_and_nontransient_errors_are_not_retried(
    monkeypatch,
    error,
    expected_error,
    expected_calls,
):
    from app.ai import llm

    class AlwaysFails:
        calls = 0

        def invoke(self, _prompt):
            self.calls += 1
            raise error

    runnable = AlwaysFails()
    monkeypatch.setattr(llm.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(llm.random, "uniform", lambda _start, _stop: 0)

    with pytest.raises(getattr(llm, expected_error)):
        llm.invoke_with_retry(runnable, "prompt")

    assert runnable.calls == expected_calls


@pytest.mark.parametrize(
    ("error", "expected_error", "status", "safe_message"),
    [
        (
            type("Unauthorized", (Exception,), {"code": 401})(
                "API key not valid. api_key=sk-test-secret "
                "Authorization: Bearer sensitive-token"
            ),
            "LLMAuthenticationError",
            "401",
            "API key not valid.",
        ),
        (
            type("QuotaExceeded", (Exception,), {"code": 429})(
                "RESOURCE_EXHAUSTED: quota exceeded"
            ),
            "LLMRateLimitError",
            "429",
            "RESOURCE_EXHAUSTED: quota exceeded",
        ),
        (
            type("UnexpectedProviderError", (Exception,), {"code": 418})(
                "Unexpected upstream response"
            ),
            "LLMProviderError",
            "418",
            "Unexpected upstream response",
        ),
    ],
)
def test_provider_failure_logs_original_sanitized_diagnostic_once(
    monkeypatch,
    caplog,
    error,
    expected_error,
    status,
    safe_message,
):
    from app.ai import llm
    from app.core.config import Settings

    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: Settings(
            llm_provider="gemini",
            gemini_api_key="sk-test-secret",
            gemini_model="gemini-3.5-flash-lite",
        ),
    )

    class AlwaysFails:
        calls = 0

        def invoke(self, _prompt):
            self.calls += 1
            raise error

    runnable = AlwaysFails()
    with caplog.at_level(logging.ERROR, logger=llm.__name__):
        with pytest.raises(getattr(llm, expected_error)) as caught:
            llm.invoke_with_retry(runnable, "private candidate answer")

    assert caught.value.__cause__ is error
    assert runnable.calls == 1
    assert caplog.text.count("AI provider request failed") == 1
    assert f"original_error_type={type(error).__name__}" in caplog.text
    assert f"http_status={status}" in caplog.text
    assert safe_message in caplog.text
    assert "sk-test-secret" not in caplog.text
    assert "sensitive-token" not in caplog.text
    assert "private candidate answer" not in caplog.text


@pytest.mark.parametrize(
    ("wrapper_type", "status", "provider_message", "expected_error"),
    [
        (
            "GoogleAuthenticationError",
            401,
            "API key not valid",
            "LLMAuthenticationError",
        ),
        (
            "GoogleRateLimitError",
            429,
            "RESOURCE_EXHAUSTED: quota exceeded",
            "LLMRateLimitError",
        ),
        (
            "GoogleInvalidRequestError",
            400,
            "Invalid request",
            "LLMProviderError",
        ),
    ],
)
def test_gemini_wrapped_provider_errors_use_cause_status_and_log_cause_type(
    monkeypatch,
    caplog,
    wrapper_type,
    status,
    provider_message,
    expected_error,
):
    from google.genai.errors import ClientError
    from langchain_google_genai import chat_models

    from app.ai import llm
    from app.core.config import Settings

    cause = ClientError(status, {"error": {"message": provider_message}})
    wrapper_class = getattr(chat_models, wrapper_type)
    wrapped_error = wrapper_class(
        f"Error calling model 'gemini-3.5-flash-lite' ({status}): {provider_message}"
    )
    wrapped_error.__cause__ = cause
    monkeypatch.setattr(
        llm,
        "get_settings",
        lambda: Settings(
            llm_provider="gemini",
            gemini_api_key="sk-test-secret",
            gemini_model="gemini-3.5-flash-lite",
        ),
    )

    class AlwaysFails:
        calls = 0

        def invoke(self, _prompt):
            self.calls += 1
            raise wrapped_error

    runnable = AlwaysFails()
    with caplog.at_level(logging.ERROR, logger=llm.__name__):
        with pytest.raises(getattr(llm, expected_error)) as caught:
            llm.invoke_with_retry(runnable, "private candidate answer")

    assert caught.value.__cause__ is wrapped_error
    assert runnable.calls == 1
    assert f"original_error_type={wrapper_type}" in caplog.text
    assert "cause_error_type=ClientError" in caplog.text
    assert f"http_status={status}" in caplog.text
    assert "sk-test-secret" not in caplog.text
    assert "private candidate answer" not in caplog.text


def test_gemini_wrapped_transient_rate_limit_retries_within_bound(monkeypatch):
    from google.genai.errors import ClientError
    from langchain_google_genai.chat_models import GoogleRateLimitError

    from app.ai import llm

    cause = ClientError(
        429,
        {"error": {"message": "Too many requests. Try again shortly."}},
    )
    wrapped_error = GoogleRateLimitError(
        "Error calling model 'gemini-3.5-flash-lite' (429): Too many requests. Try again."
    )
    wrapped_error.__cause__ = cause

    class EventuallySucceeds:
        calls = 0

        def invoke(self, _prompt):
            self.calls += 1
            if self.calls < llm.MAX_ATTEMPTS:
                raise wrapped_error
            return "success"

    runnable = EventuallySucceeds()
    monkeypatch.setattr(llm.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(llm.random, "uniform", lambda _start, _stop: 0)

    assert llm.invoke_with_retry(runnable, "prompt") == "success"
    assert runnable.calls == llm.MAX_ATTEMPTS


def test_default_and_environment_ollama_timeout_are_bounded(monkeypatch):
    from app.core.config import Settings

    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_TIMEOUT_SECONDS", raising=False)
    defaults = Settings(_env_file=None)
    assert defaults.llm_provider == "gemini"
    assert defaults.gemini_model == "gemini-3.5-flash-lite"
    assert defaults.gemini_api_key is None
    assert defaults.ollama_model == "gpt-oss:20b"
    assert defaults.ollama_timeout_seconds == 600

    monkeypatch.setenv("OLLAMA_MODEL", "gpt-oss:20b")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "600")
    settings = Settings(_env_file=None)
    assert settings.ollama_model == "gpt-oss:20b"
    assert settings.ollama_timeout_seconds == 600
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    assert Settings(_env_file=None).llm_provider == "ollama"
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "environment-test-key")
    monkeypatch.setenv("GEMINI_TIMEOUT_SECONDS", "120")
    gemini_settings = Settings(_env_file=None)
    assert gemini_settings.gemini_model == "gemini-test-model"
    assert gemini_settings.gemini_api_key.get_secret_value() == "environment-test-key"
    assert gemini_settings.gemini_timeout_seconds == 120

    with pytest.raises(ValidationError):
        Settings(_env_file=None, ollama_timeout_seconds=0)


def test_question_generation_timeout_is_classified_and_logged_safely(
    monkeypatch,
    caplog,
):
    structured = MockStructuredLLM(error=httpx.ReadTimeout("private request detail"))
    monkeypatch.setattr(
        question_service,
        "get_chat_model",
        lambda: MockChatModel(structured),
    )

    with caplog.at_level(logging.ERROR):
        with pytest.raises(question_service.QuestionGenerationTimeout):
            question_service.generate_questions("Engineer", "INTERMEDIATE", 1)

    assert "Question generation timed out" in caplog.text
    assert "private request detail" not in caplog.text


@pytest.mark.parametrize(
    ("answer", "evidence", "expected_evidence"),
    [
        (
            "A hash function maps keys to buckets.",
            "hash function maps keys to buckets",
            "hash function maps keys to buckets",
        ),
        (
            "A HASH FUNCTION maps keys to buckets.",
            "hash function MAPS keys to buckets",
            "HASH FUNCTION maps keys to buckets",
        ),
        (
            "The hash\nfunction   maps keys to buckets.",
            "The   hash function maps\nkeys to buckets",
            "The hash\nfunction   maps keys to buckets",
        ),
        (
            "A hash-function maps keys, to buckets!",
            "A hash function maps keys to buckets",
            "A hash-function maps keys, to buckets",
        ),
        (
            "Cafe\u0301 stores keys.",
            "Café stores keys.",
            "Cafe\u0301 stores keys",
        ),
    ],
    ids=["exact", "case", "whitespace", "punctuation", "unicode-normalization"],
)
def test_verbatim_evidence_accepts_harmless_formatting_differences(
    monkeypatch,
    answer,
    evidence,
    expected_evidence,
):
    result, _ = run_evaluation(
        monkeypatch,
        draft([assessment("Explain hashing", "COVERED", evidence)]),
        answer,
        ["Explain hashing"],
    )

    assert result.criterionAssessments[0].status == "COVERED"
    assert result.criterionAssessments[0].evidence == expected_evidence
    assert result.completeness == 10


@pytest.mark.parametrize(
    "evidence",
    [
        "Hashing converts keys into array positions.",
        "Encrypting passwords prevents data theft.",
    ],
    ids=["semantic-paraphrase", "fabricated"],
)
def test_nonverbatim_evidence_is_rejected(monkeypatch, evidence):
    result, _ = run_evaluation(
        monkeypatch,
        draft([assessment("Explain hashing", "COVERED", evidence)]),
        "Hashing maps keys to buckets.",
        ["Explain hashing"],
    )

    assert result.criterionAssessments[0].status == "MISSING"
    assert result.criterionAssessments[0].evidence == ""
    assert result.completeness == 0


def test_evidence_matching_does_not_ignore_semantically_significant_operators(
    monkeypatch,
):
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(
                    "Discuss complexity",
                    "COVERED",
                    "O(-1) on average",
                )
            ]
        ),
        "Lookup is O(1) on average.",
        ["Discuss complexity"],
    )

    assert result.criterionAssessments[0].status == "MISSING"
    assert result.completeness == 0


def test_evidence_matching_preserves_numeric_punctuation(monkeypatch):
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(
                    "Discuss versioning",
                    "COVERED",
                    "version 1.0",
                )
            ]
        ),
        "The version is 10.",
        ["Discuss versioning"],
    )

    assert result.criterionAssessments[0].status == "MISSING"
    assert result.completeness == 0


def test_multiple_criteria_keep_independent_verbatim_evidence(monkeypatch):
    criteria = ["Explain hashing", "Describe collisions", "Discuss complexity"]
    answer = (
        "HASHING maps keys to buckets. "
        "Separate-chaining stores colliding keys in a list. "
        "Lookup is O(1), on average."
    )
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment("Explain hashing", "COVERED", "hashing maps keys to buckets"),
                assessment(
                    "Describe collisions",
                    "PARTIALLY_COVERED",
                    "separate chaining stores colliding keys in a list",
                ),
                assessment(
                    "Discuss complexity",
                    "MISSING",
                    "",
                ),
            ]
        ),
        answer,
        criteria,
    )

    assert [item.status for item in result.criterionAssessments] == [
        "COVERED",
        "PARTIALLY_COVERED",
        "MISSING",
    ]
    assert [item.evidence for item in result.criterionAssessments] == [
        "HASHING maps keys to buckets",
        "Separate-chaining stores colliding keys in a list",
        "",
    ]
    assert result.completeness == 5


@pytest.mark.parametrize(
    ("criteria", "answer", "evidence"),
    [
        (
            [
                "Load balancing",
                "Horizontal and vertical scaling",
                "Caching",
                "Error handling and fallback strategies",
                "Monitoring and alerting",
            ],
            (
                "Load balancing distributes requests across application instances. "
                "Horizontal scaling adds instances, while vertical scaling adds "
                "resources to each instance. Caching avoids repeated database reads. "
                "Retries, circuit breakers, and graceful degradation provide error "
                "handling and fallback strategies. Monitoring and alerting track "
                "latency, errors, and saturation."
            ),
            [
                "distributes requests across application instances",
                "Horizontal scaling adds instances",
                "Caching avoids repeated database reads",
                "Retries, circuit breakers, and graceful degradation",
                "Monitoring and alerting track latency, errors, and saturation",
            ],
        ),
        (
            [
                "Argon2, bcrypt, or PBKDF2",
                "Salting passwords",
                "Key derivation functions",
                "Secure storage and encryption",
                "Secure password handling",
            ],
            (
                "Argon2, bcrypt, and PBKDF2 are password hashing algorithms. "
                "Salting passwords prevents identical passwords from sharing a "
                "stored hash. These key derivation functions use configurable work "
                "factors. Secure storage keeps password hashes in the database, "
                "with encryption at rest protecting the storage. Secure password "
                "handling avoids logging plaintext credentials and uses TLS in transit."
            ),
            [
                "Argon2, bcrypt, and PBKDF2 are password hashing algorithms",
                "Salting passwords prevents identical passwords from sharing a stored hash",
                "key derivation functions use configurable work factors",
                "encryption at rest protecting the storage",
                "avoids logging plaintext credentials and uses TLS in transit",
            ],
        ),
    ],
    ids=["backend-scalability", "password-security"],
)
def test_representative_domain_answers_accept_valid_verbatim_evidence(
    monkeypatch,
    criteria,
    answer,
    evidence,
):
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(criterion, "COVERED", quote)
                for criterion, quote in zip(criteria, evidence, strict=True)
            ]
        ),
        answer,
        criteria,
    )

    assert [item.criterion for item in result.criterionAssessments] == criteria
    assert [item.status for item in result.criterionAssessments] == ["COVERED"] * 5
    assert [item.evidence for item in result.criterionAssessments] == evidence
    assert result.completeness == 10


@pytest.mark.parametrize(
    ("criteria", "answer", "evidence", "unmatched_quote"),
    [
        (
            [
                "Load balancing",
                "Horizontal and vertical scaling",
                "Caching",
                "Error handling and fallback strategies",
                "Monitoring and alerting",
            ],
            (
                "Load balancing distributes requests across application instances. "
                "Horizontal scaling adds instances, while vertical scaling adds "
                "resources to each instance. Caching avoids repeated database reads. "
                "Retries, circuit breakers, and graceful degradation provide error "
                "handling and fallback strategies. Monitoring and alerting track "
                "latency, errors, and saturation."
            ),
            [
                "load balancing routes incoming traffic between service replicas",
                "Horizontal scaling adds instances",
                "Caching avoids repeated database reads",
                "Retries, circuit breakers, and graceful degradation",
                "Monitoring and alerting track latency, errors, and saturation",
            ],
            "load balancing routes incoming traffic between service replicas",
        ),
        (
            [
                "Argon2, bcrypt, or PBKDF2",
                "Salting passwords",
                "Key derivation functions",
                "Secure storage and encryption",
                "Secure password handling",
            ],
            (
                "Argon2, bcrypt, and PBKDF2 are password hashing algorithms. "
                "Salting passwords prevents identical passwords from sharing a "
                "stored hash. These key derivation functions use configurable work "
                "factors. Secure storage keeps password hashes in the database, "
                "with encryption at rest protecting the storage. Secure password "
                "handling avoids logging plaintext credentials and uses TLS in transit."
            ),
            [
                "the salt makes equal passwords produce different stored digests",
                "Salting passwords prevents identical passwords from sharing a stored hash",
                "key derivation functions use configurable work factors",
                "encryption at rest protecting the storage",
                "avoids logging plaintext credentials and uses TLS in transit",
            ],
            "the salt makes equal passwords produce different stored digests",
        ),
    ],
    ids=["backend-scalability", "password-security"],
)
def test_representative_answers_log_verbatim_evidence_downgrades_without_content(
    monkeypatch,
    caplog,
    criteria,
    answer,
    evidence,
    unmatched_quote,
):
    caplog.set_level("DEBUG", logger=answer_service.__name__)
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment(criterion, "COVERED", quote)
                for criterion, quote in zip(criteria, evidence, strict=True)
            ]
        ),
        answer,
        criteria,
    )

    assert [item.status for item in result.criterionAssessments] == [
        "MISSING",
        "COVERED",
        "COVERED",
        "COVERED",
        "COVERED",
    ]
    assert result.completeness == 8
    assert "matched_exactly_once=True" in caplog.text
    assert "raw_status=COVERED" in caplog.text
    assert "evidence_valid=False" in caplog.text
    assert "final_status=MISSING" in caplog.text
    assert "reason=evidence_not_found_in_candidate_answer" in caplog.text
    assert answer not in caplog.text
    assert unmatched_quote not in caplog.text


def test_diagnostics_distinguish_llm_missing_from_evidence_validation_failure(
    caplog,
):
    caplog.set_level("DEBUG", logger=answer_service.__name__)
    assessments = [
        CriterionAssessmentDraft.model_validate(
            assessment("LLM marked missing", "MISSING", "matching phrase")
        ),
        CriterionAssessmentDraft.model_validate(
            assessment("Quote not found", "COVERED", "paraphrased quote")
        ),
    ]

    result = answer_service.validate_criterion_assessments(
        assessments,
        ["LLM marked missing", "Quote not found"],
        "A matching phrase appears here.",
    )

    assert [item.status for item in result] == ["MISSING", "MISSING"]
    assert "raw_status=MISSING evidence_valid=True final_status=MISSING reason=llm_marked_missing" in caplog.text
    assert "raw_status=COVERED evidence_valid=False final_status=MISSING reason=evidence_not_found_in_candidate_answer" in caplog.text
    assert "A matching phrase appears here." not in caplog.text
    assert "paraphrased quote" not in caplog.text


def test_invalid_follow_up_is_discarded_without_losing_valid_evaluation(monkeypatch):
    result, _ = run_evaluation(
        monkeypatch,
        draft(
            [
                assessment("Explain hashing", "COVERED", "hash function"),
                assessment("Describe collisions", "COVERED", "separate chains"),
                assessment("Discuss complexity", "COVERED", "constant time"),
            ],
            suggestedFollowUp="Ask about concurrency?",
            suggestedFollowUpCriteria=["Concurrency", " concurrency  "],
        ),
        "A hash function; separate chains; constant time.",
    )
    assert result.evaluationStatus == "COMPLETED"
    assert result.overallScore is not None
    assert result.suggestedFollowUp is None
    assert result.suggestedFollowUpCriteria == []


def test_question_generation_returns_structured_questions_without_external_llm(
    monkeypatch,
):
    structured = MockStructuredLLM(
        result={
            "questions": [
                {
                    "questionText": "Explain a database transaction.",
                    "evaluationCriteria": ["Atomicity", "Isolation"],
                }
            ]
        }
    )
    chat_model = MockChatModel(structured)
    monkeypatch.setattr(
        question_service,
        "get_chat_model",
        lambda: chat_model,
    )
    result = question_service.generate_questions("Backend Engineer", "ADVANCED", 1)
    assert result[0].question_text == "Explain a database transaction."
    assert result[0].evaluation_criteria == ["Atomicity", "Isolation"]
    assert chat_model.structured_output_options == {"method": "json_schema"}


def test_evaluation_requests_json_schema_and_preserves_criteria(monkeypatch):
    structured = MockStructuredLLM(
        result=draft(
            [assessment("Explain transactions", "COVERED", "groups operations")]
        )
    )
    chat_model = MockChatModel(structured)

    monkeypatch.setattr(answer_service, "get_chat_model", lambda: chat_model)
    result = answer_service.evaluate_answer(
        "Explain transactions.",
        "A transaction groups operations.",
        "Backend Engineer",
        "INTERMEDIATE",
        ["Explain transactions"],
    )

    assert result.evaluationStatus == "COMPLETED"
    assert result.criterionAssessments[0].status == "COVERED"
    assert chat_model.structured_output_options == {
        "method": "json_schema",
        "include_raw": True,
    }


@pytest.mark.parametrize(
    "question",
    [
        {"questionText": "  ", "evaluationCriteria": ["Criterion"]},
        {"questionText": "A valid question?", "evaluationCriteria": []},
        {"questionText": "A valid question?", "evaluationCriteria": [" "]},
        {
            "questionText": "A valid question?",
            "evaluationCriteria": ["Criterion", " criterion "],
        },
    ],
)
def test_generated_questions_reject_blank_or_duplicate_criteria(question):
    from app.schemas.question import GeneratedQuestion

    with pytest.raises(ValidationError):
        GeneratedQuestion.model_validate(question)


def test_question_generation_rejects_malformed_and_wrong_count_output(monkeypatch):
    malformed = MockStructuredLLM(result={"questions": [{"questionText": "No criteria"}]})
    monkeypatch.setattr(
        question_service,
        "get_chat_model",
        lambda: MockChatModel(malformed),
    )
    with pytest.raises(question_service.QuestionGenerationError):
        question_service.generate_questions("Engineer", "INTERMEDIATE", 1)

    wrong_count = MockStructuredLLM(
        result={
            "questions": [
                {
                    "questionText": "One question?",
                    "evaluationCriteria": ["Criterion"],
                }
            ]
        }
    )
    monkeypatch.setattr(
        question_service,
        "get_chat_model",
        lambda: MockChatModel(wrong_count),
    )
    with pytest.raises(question_service.QuestionGenerationError, match="unexpected"):
        question_service.generate_questions("Engineer", "INTERMEDIATE", 2)


def test_resume_schedule_rejects_wrong_stacks_and_unbalanced_questions(monkeypatch):
    from app.ai.services.project_plan import extract_projects, matches_schedule
    from app.schemas.question import GeneratedQuestion

    resume = """Selected Projects
Atlas   Quote system
React, PostgreSQL
Built quotes.
Beacon - Support
Python, SQLite
Handled tickets.
Comet
Tech stack: React, FastAPI
Built a scheduler."""
    projects = extract_projects(resume)
    assert [p.name for p in projects] == ["Atlas", "Beacon", "Comet"]
    assert extract_projects("Built a backend using Python and SQLite") == []
    questions = [
        GeneratedQuestion(question_text=f"How does {p.name} use {tech}?",
                          evaluation_criteria=["Explain tradeoffs"])
        for p, tech in zip(projects, ["Postgres", "SQLite", "React"])
    ]
    assert matches_schedule(questions * 2, projects, 6)
    assert matches_schedule(questions + questions[:1], projects, 4)
    assert not matches_schedule(questions[::-1], projects, 3)
    assert not matches_schedule(questions[:1] * 3, projects, 3)
    bad = questions[1].model_copy(update={"evaluation_criteria": ["PostgreSQL indexes"]})
    wrong = [questions[0], bad, questions[2]]
    assert not matches_schedule(wrong, projects, 3)
    bad.question_text = "How would Beacon migrate from SQLite to PostgreSQL?"
    bad.evaluation_criteria = ["Indexes"]
    assert not matches_schedule(wrong, projects, 3)
    responses = iter([wrong, questions, wrong, wrong])
    monkeypatch.setattr(question_service, "get_chat_model", lambda: MockChatModel(None))
    monkeypatch.setattr(question_service, "invoke_with_retry",
                        lambda *args: {"questions": next(responses)})
    assert question_service.generate_questions("Engineer", "INTERMEDIATE", 3, resume) == questions
    with pytest.raises(question_service.QuestionGenerationError, match="project order"):
        question_service.generate_questions("Engineer", "INTERMEDIATE", 3, resume)

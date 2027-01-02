import json
import logging
import re
import unicodedata
from typing import Any, TypeAlias

from app.ai.llm import get_chat_model, invoke_with_retry
from app.core.config import get_settings
from app.schemas.evaluation import (
    AnswerEvaluationDraft,
    AnswerEvaluationResponse,
    CriterionAssessment,
    CriterionAssessmentDraft,
)


logger = logging.getLogger(__name__)
Assessment: TypeAlias = CriterionAssessment | CriterionAssessmentDraft


def _parse_evaluation_output(result: Any) -> AnswerEvaluationDraft:
    if not (
        isinstance(result, dict)
        and "parsed" in result
        and "raw" in result
    ):
        return AnswerEvaluationDraft.model_validate(result)

    if result["parsed"] is not None:
        return AnswerEvaluationDraft.model_validate(result["parsed"])

    raw_content = getattr(result["raw"], "content", None)
    if not isinstance(raw_content, str):
        raise ValueError("LLM returned an unparseable structured evaluation")
    payload = json.loads(raw_content)
    assessments = payload.get("criterionAssessments")
    if isinstance(assessments, list):
        for item in assessments:
            if isinstance(item, dict):
                item.setdefault("evidence", "")
    return AnswerEvaluationDraft.model_validate(payload)


def normalize_criterion(criterion: str) -> str:
    return " ".join(criterion.split()).casefold()


def _requires_code_example(criterion: str) -> bool:
    normalized = normalize_criterion(criterion)
    return "example" in normalized and any(
        term in normalized
        for term in ("code", "function", "callback", "promise", "pattern")
    )


def _contains_code_example(evidence: str) -> bool:
    code_patterns = (
        r"```[\s\S]+?```",
        r"`[^`\r\n]*(?:\(|=>|=|;)[^`\r\n]*`",
        r"\b(?:const|let|var)\s+[$\w]+\s*=",
        r"\bfunction\s+[$\w]+\s*\([^)]*\)\s*\{[\s\S]*?\}",
        r"\b(?:async\s+)?[$\w]+\s*=>",
        r"\bdef\s+[$\w]+\s*\([^)]*\)\s*:[ \t]*(?:\S|(?:\r?\n[ \t]+\S))",
        r"\bclass\s+[$\w]+\s*[:{]",
        r"\b(?:public|private|static)\s+[\w<>\[\]]+\s+[\w$]+\s*"
        r"\([^)]*\)\s*(?:\{|=>)",
        r"\b[A-Za-z_$][\w$]*\s*\([^()\r\n]*\)\s*(?:;|\{)",
    )
    return any(re.search(pattern, evidence) for pattern in code_patterns)


def validate_input_criteria(evaluation_criteria: list[str]) -> None:
    if not evaluation_criteria:
        raise ValueError("At least one evaluation criterion is required")
    normalized = [normalize_criterion(item) for item in evaluation_criteria]
    if any(not criterion for criterion in normalized):
        raise ValueError("Evaluation criteria must not be blank")
    if len(set(normalized)) != len(normalized):
        raise ValueError("Evaluation criteria must not contain duplicates")


def find_verbatim_evidence(candidate_answer: str, evidence: str) -> str | None:
    def tokens(text: str) -> list[tuple[str, int, int]]:
        result: list[tuple[str, int, int]] = []
        token_start: int | None = None
        token_chars: list[str] = []

        for index, character in enumerate(text):
            category = unicodedata.category(character)[0]
            if category in {"L", "N"} or (category == "M" and token_chars):
                if token_start is None:
                    token_start = index
                token_chars.append(character)
                continue

            if token_chars:
                normalized = unicodedata.normalize(
                    "NFKC",
                    "".join(token_chars).casefold(),
                )
                result.append((normalized, token_start, index))
                token_start = None
                token_chars = []

            significant_punctuation = (
                category == "S"
                or character in {"_", "*", "/", "%", "&"}
                or (
                    character == "!"
                    and index + 1 < len(text)
                    and text[index + 1] == "="
                )
                or (
                    character in {".", ",", ":"}
                    and index > 0
                    and index + 1 < len(text)
                    and text[index - 1].isdigit()
                    and text[index + 1].isdigit()
                )
                or (
                    character == "-"
                    and (
                        (index > 0 and text[index - 1].isdigit())
                        or (index + 1 < len(text) and text[index + 1].isdigit())
                    )
                )
            )
            if significant_punctuation:
                normalized = unicodedata.normalize("NFKC", character.casefold())
                result.append((normalized, index, index + 1))

        if token_chars:
            normalized = unicodedata.normalize(
                "NFKC",
                "".join(token_chars).casefold(),
            )
            result.append((normalized, token_start, len(text)))
        return result

    evidence_tokens = [token for token, _, _ in tokens(evidence)]
    answer_tokens = tokens(candidate_answer)
    if not evidence_tokens:
        return None

    token_count = len(evidence_tokens)
    for start in range(len(answer_tokens) - token_count + 1):
        if [
            token for token, _, _ in answer_tokens[start : start + token_count]
        ] == evidence_tokens:
            return candidate_answer[
                answer_tokens[start][1] : answer_tokens[start + token_count - 1][2]
            ]
    return None


def validate_criterion_assessments(
    assessments: list[Assessment],
    evaluation_criteria: list[str],
    candidate_answer: str,
    *,
    first_criterion_index: int = 1,
) -> list[CriterionAssessment]:
    """Validate quote existence; semantic support remains an LLM judgment."""
    validate_input_criteria(evaluation_criteria)
    allowed = {normalize_criterion(item) for item in evaluation_criteria}
    by_criterion: dict[str, list[Assessment]] = {}
    for assessment in assessments:
        normalized = normalize_criterion(assessment.criterion)
        if normalized in allowed:
            by_criterion.setdefault(normalized, []).append(assessment)

    validated = []
    for index, criterion in enumerate(
        evaluation_criteria,
        start=first_criterion_index,
    ):
        matches = by_criterion.get(normalize_criterion(criterion), [])
        matched_exactly_once = len(matches) == 1
        raw_status = matches[0].status if matched_exactly_once else None
        evidence = (
            find_verbatim_evidence(candidate_answer, matches[0].evidence)
            if matched_exactly_once
            else None
        )
        evidence_valid = evidence is not None

        if not matched_exactly_once:
            final = CriterionAssessment(criterion=criterion, status="MISSING")
            reason = "draft_assessment_count_not_one"
        elif raw_status == "MISSING":
            final = CriterionAssessment(criterion=criterion, status="MISSING")
            reason = "llm_marked_missing"
        elif not evidence_valid:
            final = CriterionAssessment(criterion=criterion, status="MISSING")
            reason = "evidence_not_found_in_candidate_answer"
        elif (
            _requires_code_example(criterion)
            and not _contains_code_example(evidence or "")
        ):
            final = CriterionAssessment(criterion=criterion, status="MISSING")
            reason = "required_code_example_not_present"
        else:
            final = CriterionAssessment(
                criterion=criterion,
                status=raw_status,
                evidence=evidence or "",
            )
            reason = None

        # Debug diagnostics intentionally omit criterion text, candidate answers,
        # and evidence quotes; they distinguish model classification from quote
        # validation without logging candidate content.
        logger.debug(
            "Criterion validation diagnostic: index=%d "
            "matched_exactly_once=%s raw_status=%s evidence_valid=%s "
            "final_status=%s reason=%s",
            index,
            matched_exactly_once,
            raw_status or "UNAVAILABLE",
            evidence_valid,
            final.status,
            reason or "none",
        )
        validated.append(final)
    return validated


def calculate_completeness(assessments: list[CriterionAssessment]) -> float:
    if not assessments:
        raise ValueError("Cannot calculate completeness without criterion assessments")
    points = {"COVERED": 1.0, "PARTIALLY_COVERED": 0.5, "MISSING": 0.0}
    return round(sum(points[item.status] for item in assessments) / len(assessments) * 10, 2)


def build_strengths(assessments: list[CriterionAssessment]) -> list[str]:
    return [item.criterion for item in assessments if item.status == "COVERED"]


def build_feedback(assessments: list[CriterionAssessment]) -> str:
    partial = [item.criterion for item in assessments if item.status == "PARTIALLY_COVERED"]
    missing = [item.criterion for item in assessments if item.status == "MISSING"]
    messages = []
    if partial:
        messages.append(
            "Expand your explanation of the partially addressed criteria: "
            + "; ".join(partial)
            + "."
        )
    if missing:
        messages.append(
            "Address the criteria not demonstrated in the answer: "
            + "; ".join(missing)
            + "."
        )
    if not messages:
        messages.append(
            "All supplied criteria were addressed; continue supporting each "
            "explanation with clear technical reasoning."
        )
    return " ".join(messages)


def sanitize_follow_up(
    question: str | None,
    criteria: list[str] | None,
) -> tuple[str | None, list[str]]:
    if not question or not question.strip() or not criteria:
        return None, []
    cleaned = [" ".join(item.split()) if item else "" for item in criteria]
    normalized = [normalize_criterion(item) for item in cleaned]
    if any(not item for item in normalized) or len(set(normalized)) != len(normalized):
        return None, []
    return question.strip(), cleaned


def safe_fallback(error: Exception) -> AnswerEvaluationResponse:
    settings = get_settings()
    logger.error(
        "Answer evaluation failed; returning an explicit safe fallback "
        "(provider=%s error_type=%s)",
        settings.llm_provider,
        type(error).__name__,
    )
    return AnswerEvaluationResponse(
        evaluationStatus="FAILED",
        feedback=(
            "Automated evaluation could not be completed. Scores and criteria "
            "are unverified; do not interpret this result as an assessment of "
            "the candidate. Please retry the evaluation."
        ),
    )


def evaluate_answer(
    question: str,
    candidate_answer: str,
    target_role: str,
    difficulty: str,
    evaluation_criteria: list[str],
) -> AnswerEvaluationResponse:
    validate_input_criteria(evaluation_criteria)
    if not candidate_answer.strip():
        raise ValueError("Candidate answer must not be blank")

    evaluation: AnswerEvaluationDraft | None = None
    assessments: list[CriterionAssessment] = []
    received_assessments = 0

    for index, criterion in enumerate(evaluation_criteria, start=1):
        prompt = f"""
You are an experienced and fair technical interviewer.
Keep follow-ups technical. Exclude HR screening, behavioral questions,
culture fit and compensation discussions.

Evaluate the candidate's technical accuracy, clarity, and depth on a 0-10 scale.
Assess the one supplied criterion independently. Use only the candidate's
answer and copy the supplied criterion label exactly.

Use these status definitions:
- COVERED: all essential parts of the criterion are adequately and accurately
  demonstrated. Do not require extra detail not requested by the criterion.
- PARTIALLY_COVERED: relevant substance is present, but an essential part of
  the criterion is missing or incorrect.
- MISSING: the candidate does not meaningfully address the criterion.

Conceptual criteria can be satisfied by a correct explanation without code. A
clear, accurate stated contrast satisfies a comparison criterion. For criteria
asking when each of two approaches is appropriate, a valid use condition for
both is sufficient, even if stated generally; it is PARTIALLY_COVERED only if
one condition is absent or incorrect. A pattern's stated purpose or use is
itself a scenario; do not demand a separate named application or more specific
story when the answer already says when it is appropriate.

For criteria that ask for an example of a function or explicitly require a
code example, mark COVERED only when executable code is actually present in
the candidate's answer. A prose definition, a mention of an API or technology,
or an example invented from general knowledge is not code. Never infer that
the candidate gave an example that is absent from the answer.

Return exactly one assessment with:
- criterion: the original criterion label, unchanged
- status: COVERED, PARTIALLY_COVERED, or MISSING
- evidence: REQUIRED for COVERED and PARTIALLY_COVERED; one contiguous excerpt
  copied directly from the candidate's answer, preserving its wording. Use an
  empty string only for MISSING. Never paraphrase or invent evidence.

Do not treat keywords or verbatim phrases alone as proof. Do not combine
separate parts of the answer or use knowledge not stated in it. Do not return
strengths, completeness, overall scores, missing concepts, or criteria that
were not supplied. Provide actionable feedback and, if useful, a technical
follow-up question. Any suggested follow-up and its criteria must be directly
related: each criterion must describe an assessable part of the suggested
follow-up question. Do not provide criteria for the original question as
follow-up criteria.

Target role: {target_role}
Difficulty: {difficulty}

QUESTION:
{question}

CANDIDATE ANSWER:
{candidate_answer}

SUPPLIED EVALUATION CRITERIA:
 - {criterion}

Return only the structured response matching the required schema.
"""
        try:
            structured_llm = get_chat_model().with_structured_output(
                AnswerEvaluationDraft,
                method="json_schema",
                include_raw=True,
            )
            current_evaluation = _parse_evaluation_output(
                invoke_with_retry(structured_llm, prompt)
            )
        except Exception as error:
            settings = get_settings()
            logger.error(
                "Criterion evaluation failed (provider=%s index=%d error_type=%s)",
                settings.llm_provider,
                index,
                type(error).__name__,
            )
            return safe_fallback(error)

        if evaluation is None:
            evaluation = current_evaluation

        if len(current_evaluation.criterionAssessments) != 1:
            logger.debug(
                "Criterion validation diagnostic: index=%d "
                "matched_exactly_once=False raw_status=UNAVAILABLE "
                "evidence_valid=False final_status=MISSING "
                "reason=assessment_count_not_one",
                index,
            )
            return safe_fallback(
                ValueError("LLM returned an unexpected number of criterion assessments")
            )

        received_assessments += 1
        model_assessment = current_evaluation.criterionAssessments[0]
        criterion_label_matched = (
            normalize_criterion(model_assessment.criterion)
            == normalize_criterion(criterion)
        )
        if not criterion_label_matched:
            logger.debug(
                "Criterion label diagnostic: index=%d exact_match=False "
                "using_single_criterion_request=True",
                index,
            )
        assessments.extend(
            validate_criterion_assessments(
                [
                    model_assessment.model_copy(
                        update={"criterion": criterion}
                    )
                ],
                [criterion],
                candidate_answer,
                first_criterion_index=index,
            )
        )

    if evaluation is None or not received_assessments:
        return safe_fallback(ValueError("LLM returned no criterion assessments"))

    completeness = calculate_completeness(assessments)
    overall_score = round(
        evaluation.technicalAccuracy * 0.40
        + completeness * 0.30
        + evaluation.clarity * 0.15
        + evaluation.depth * 0.15,
        2,
    )
    suggested_follow_up, suggested_follow_up_criteria = sanitize_follow_up(
        evaluation.suggestedFollowUp,
        evaluation.suggestedFollowUpCriteria,
    )
    return AnswerEvaluationResponse(
        evaluationStatus="COMPLETED",
        technicalAccuracy=evaluation.technicalAccuracy,
        completeness=completeness,
        clarity=evaluation.clarity,
        depth=evaluation.depth,
        overallScore=overall_score,
        criterionAssessments=assessments,
        strengths=build_strengths(assessments),
        missingConcepts=[
            item.criterion for item in assessments if item.status == "MISSING"
        ],
        feedback=build_feedback(assessments),
        suggestedFollowUp=suggested_follow_up,
        suggestedFollowUpCriteria=suggested_follow_up_criteria,
    )

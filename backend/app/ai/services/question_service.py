import logging

from app.ai.llm import (
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    get_chat_model,
    invoke_with_retry,
)
from app.core.config import get_settings
from app.schemas.question import GeneratedQuestion, QuestionGenerationResponse


logger = logging.getLogger(__name__)


class QuestionGenerationError(RuntimeError):
    pass


class QuestionGenerationTimeout(QuestionGenerationError):
    pass


class QuestionGenerationRateLimit(QuestionGenerationError):
    pass


def generate_questions(
    target_role: str,
    difficulty: str,
    number_of_questions: int,
) -> list[GeneratedQuestion]:
    prompt = f"""
You are an experienced technical interviewer.

Generate exactly {number_of_questions} technical interview questions for
the role of {target_role}.

Difficulty: {difficulty}

For every question, provide:
- questionText: a concise, technically accurate question
- evaluationCriteria: a non-empty list of specific, independently assessable
  concepts that a good answer should address

Avoid duplicate questions. Criteria must be relevant to their question, concrete,
and useful for evaluating a candidate answer. Return only the structured output.
"""
    try:
        structured_llm = get_chat_model().with_structured_output(
            QuestionGenerationResponse,
            method="json_schema",
        )
        response = QuestionGenerationResponse.model_validate(
            invoke_with_retry(structured_llm, prompt)
        )
    except LLMTimeoutError as error:
        settings = get_settings()
        logger.error(
            "Question generation timed out (provider=%s model=%s)",
            settings.llm_provider,
            settings.gemini_model
            if settings.llm_provider == "gemini"
            else settings.ollama_model,
        )
        raise QuestionGenerationTimeout(
            "Question generation timed out while waiting for the AI provider"
        ) from error
    except LLMRateLimitError as error:
        raise QuestionGenerationRateLimit(str(error)) from error
    except Exception as error:
        if not isinstance(error, LLMProviderError):
            settings = get_settings()
            logger.error(
                "Question generation failed (provider=%s error_type=%s)",
                settings.llm_provider,
                type(error).__name__,
            )
        message = (
            str(error)
            if isinstance(error, LLMProviderError)
            else "AI provider failed to generate valid questions"
        )
        raise QuestionGenerationError(message) from error

    if len(response.questions) != number_of_questions:
        raise QuestionGenerationError(
            "AI model returned an unexpected number of questions"
        )
    return response.questions

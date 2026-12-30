
import logging
from app.core.config import get_settings
from app.ai.llm import get_chat_model
from app.schemas.question import (
    QuestionGenerationResponse,
)

logging.disable(logging.CRITICAL)

settings = get_settings()

print("Provider:", settings.llm_provider)
print("Model:", settings.gemini_model)
print("API key configured:", bool(
    settings.gemini_api_key
    and settings.gemini_api_key.get_secret_value().strip()
))


def exception_chain(error):
    chain = []
    current = error
    seen = set()

    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(type(current).__name__)
        current = current.__cause__ or current.__context__

    return " -> ".join(chain)


def safe_status(error):
    current = error
    seen = set()

    while current is not None and id(current) not in seen:
        seen.add(id(current))

        for name in ("status_code", "code"):
            value = getattr(current, name, None)
            if isinstance(value, int):
                return value

        response = getattr(current, "response", None)
        value = getattr(response, "status_code", None)

        if isinstance(value, int):
            return value

        current = current.__cause__ or current.__context__

    return None


def run_probe(label, operation):
    print(f"\n--- {label} ---")

    try:
        result = operation()
        print("Result: SUCCESS")
        return result

    except Exception as error:
        print("Result: FAILED")
        print("Exception chain:", exception_chain(error))
        print("HTTP status:", safe_status(error))
        print("Error message:", str(type(error).__name__))
        return None


model = get_chat_model()

run_probe(
    "Basic Gemini text request",
    lambda: model.invoke("Reply with the single word OK.")
)


def structured_request():
    structured_model = model.with_structured_output(
        QuestionGenerationResponse,
        method="json_schema",
    )

    return structured_model.invoke(
        """
        Generate exactly 2 technical interview questions
        for a Java Backend Developer at INTERMEDIATE difficulty.

        Each question must have questionText and a non-empty
        evaluationCriteria list. Return structured output.
        """
    )


result = run_probe(
    "Gemini structured question generation",
    structured_request,
)

if result is not None:
    validated = QuestionGenerationResponse.model_validate(result)
    print("Schema validation: SUCCESS")
    print("Question count:", len(validated.questions))

import logging
import random
import re
import time
from functools import lru_cache
from typing import Any

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

from app.core.config import get_settings


logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
MAX_DIAGNOSTIC_LENGTH = 400


def _exception_chain(error: Exception) -> tuple[Exception, ...]:
    chain = []
    seen = set()
    current: Exception | None = error
    while current is not None and id(current) not in seen and len(chain) < 8:
        chain.append(current)
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return tuple(chain)


def _safe_error_message(error: Exception, api_key: str | None) -> str:
    error_name = type(error).__name__.casefold()
    if isinstance(error, (httpx.TimeoutException, TimeoutError)) or "timeout" in error_name:
        return "provider request timed out"
    if isinstance(error, (httpx.NetworkError, ConnectionError)):
        return "provider network request failed"

    message = str(error)
    if api_key:
        message = message.replace(api_key, "[REDACTED]")
    message = re.sub(
        r"(?i)\bAIza[0-9A-Za-z_-]{20,}\b",
        "[REDACTED]",
        message,
    )
    message = re.sub(
        r"(?i)\bBearer\s+\S+",
        "Bearer [REDACTED]",
        message,
    )
    message = re.sub(
        r"(?i)(authorization|x-goog-api-key|api[_-]?key)\s*[:=]\s*"
        r"([\"']?)[^\s,;}\]]+",
        r"\1=[REDACTED]",
        message,
    )
    message = re.sub(r"https?://\S+", "[URL REDACTED]", message)
    message = re.sub(
        r"(?i)\b(contents|candidateAnswer|candidate_answer|prompt|"
        r"request[_ -]?(?:body|payload)|headers)\s*[:=]\s*.+",
        r"\1=[REDACTED]",
        message,
    )
    message = " ".join(message.split())
    return message[:MAX_DIAGNOSTIC_LENGTH] or "<empty error message>"


class LLMProviderError(RuntimeError):
    pass


class LLMConfigurationError(LLMProviderError):
    pass


class LLMAuthenticationError(LLMProviderError):
    pass


class LLMRateLimitError(LLMProviderError):
    pass


class LLMTimeoutError(LLMProviderError):
    pass


class LLMNetworkError(LLMProviderError):
    pass


def _status_code(error: Exception) -> int | None:
    for cause in _exception_chain(error):
        for candidate in (
            getattr(cause, "status_code", None),
            getattr(cause, "code", None),
            getattr(getattr(cause, "response", None), "status_code", None),
        ):
            try:
                return int(candidate)
            except (TypeError, ValueError):
                continue
    return None


def _is_quota_error(error: Exception) -> bool:
    details = " ".join(
        str(value)
        for cause in _exception_chain(error)
        for value in (
            getattr(cause, "message", ""),
            getattr(cause, "status", ""),
            cause,
        )
    ).casefold()
    return any(term in details for term in ("quota", "billing", "resource_exhausted"))


def _is_transient_rate_limit(error: Exception) -> bool:
    details = " ".join(
        str(value)
        for cause in _exception_chain(error)
        for value in (getattr(cause, "message", ""), cause)
    ).casefold()
    return any(term in details for term in ("rate limit", "too many requests", "try again"))


def _retryable(error: Exception) -> bool:
    status = _status_code(error)
    if status == 429:
        return not _is_quota_error(error) and _is_transient_rate_limit(error)
    if status in {408, 500, 502, 503, 504}:
        return True
    if any(
        isinstance(
            cause,
            (httpx.TimeoutException, httpx.NetworkError, TimeoutError, ConnectionError),
        )
        for cause in _exception_chain(error)
    ):
        return True
    error_names = {type(cause).__name__.casefold() for cause in _exception_chain(error)}
    return bool(
        error_names
        & {"deadlineexceeded", "serviceunavailable", "toomanyrequests"}
    )


def _provider_error(error: Exception) -> LLMProviderError:
    provider = get_settings().llm_provider
    status = _status_code(error)
    if status in {401, 403}:
        return LLMAuthenticationError(
            "Gemini authentication failed. Check GEMINI_API_KEY."
            if provider == "gemini"
            else "Ollama authentication failed. Check the Ollama server configuration."
        )
    if status == 429:
        return LLMRateLimitError(
            "Gemini rate limit or quota was reached. Check the project's Gemini quota."
            if provider == "gemini"
            else "The AI provider rate limit was reached."
        )
    chain = _exception_chain(error)
    if any(
        isinstance(cause, (httpx.TimeoutException, TimeoutError))
        for cause in chain
    ) or status in {
        408,
        504,
    }:
        return LLMTimeoutError("The configured AI provider request timed out.")
    if any(
        isinstance(cause, (httpx.NetworkError, ConnectionError))
        for cause in chain
    ):
        return LLMNetworkError("The configured AI provider could not be reached.")
    error_names = {type(cause).__name__.casefold() for cause in chain}
    if error_names & {"deadlineexceeded", "timeoutexception"}:
        return LLMTimeoutError("The configured AI provider request timed out.")
    if error_names & {"toomanyrequests", "resourceexhausted"}:
        return LLMRateLimitError(
            "Gemini rate limit or quota was reached. Check the project's Gemini quota."
            if provider == "gemini"
            else "The AI provider rate limit was reached."
        )
    return LLMProviderError("The configured AI provider failed to complete the request.")


def invoke_with_retry(runnable: Any, prompt: str) -> Any:
    settings = get_settings()

    def log_provider_failure(error: Exception, attempt: int) -> None:
        api_key = (
            settings.gemini_api_key.get_secret_value()
            if settings.gemini_api_key is not None
            else None
        )
        logger.error(
            "AI provider request failed "
            "(provider=%s model=%s attempt=%d original_error_type=%s "
            "cause_error_type=%s "
            "http_status=%s message=%s)",
            settings.llm_provider,
            settings.gemini_model
            if settings.llm_provider == "gemini"
            else settings.ollama_model,
            attempt,
            type(error).__name__,
            type(_exception_chain(error)[-1]).__name__,
            _status_code(error),
            _safe_error_message(error, api_key),
        )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return runnable.invoke(prompt)
        except Exception as error:
            if not _retryable(error):
                log_provider_failure(error, attempt)
                raise _provider_error(error) from error
            if attempt == MAX_ATTEMPTS:
                log_provider_failure(error, attempt)
                raise _provider_error(error) from error
            delay = min(0.5 * (2 ** (attempt - 1)) + random.uniform(0, 0.25), 2.0)
            logger.warning(
                "Retrying transient AI provider failure "
                "(provider=%s attempt=%d/%d error_type=%s delay_seconds=%.2f)",
                settings.llm_provider,
                attempt,
                MAX_ATTEMPTS,
                type(error).__name__,
                delay,
            )
            time.sleep(delay)
    raise RuntimeError("AI provider invocation exited unexpectedly")


@lru_cache
def get_chat_model(timeout_seconds: float | None = None) -> BaseChatModel:
    settings = get_settings()
    if settings.llm_provider == "gemini":
        if (
            settings.gemini_api_key is None
            or not settings.gemini_api_key.get_secret_value().strip()
        ):
            raise LLMConfigurationError(
                "GEMINI_API_KEY must be configured when LLM_PROVIDER=gemini."
            )
        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            api_key=settings.gemini_api_key.get_secret_value(),
            temperature=0,
            timeout=timeout_seconds or settings.gemini_timeout_seconds,
            max_retries=0,
        )
    if settings.llm_provider == "ollama":
        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=0,
            reasoning=(
                "low" if settings.ollama_model.startswith("gpt-oss") else None
            ),
            num_ctx=4096,
            num_predict=1024,
            client_kwargs={"timeout": timeout_seconds or settings.ollama_timeout_seconds},
        )
    raise LLMConfigurationError("LLM_PROVIDER must be either gemini or ollama.")

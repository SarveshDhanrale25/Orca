import asyncio
import logging
from groq import AsyncGroq
from app.config import settings

log = logging.getLogger("orca.llm")


class LLMError(Exception):
    """Raised when every model/retry has failed."""


class GroqClient:
    def __init__(self) -> None:
        self._client = AsyncGroq(
            api_key=settings.groq_api_key or "missing",
            timeout=settings.llm_timeout_s,
            max_retries=0,           # we do our own retry/fallback below
        )
        self._models = [settings.groq_model, settings.groq_fallback_model]

    @property
    def enabled(self) -> bool:
        return bool(settings.groq_api_key)

    async def chat(self, messages: list[dict], tools: list[dict] | None = None,
                   temperature: float = 0.0, max_tokens: int = 500):
        """Returns the assistant message object. Tries primary model, then fallback."""
        if not self.enabled:
            raise LLMError("GROQ_API_KEY not set")

        last: Exception | None = None
        for model in self._models:
            for attempt in range(settings.llm_retries + 1):
                try:
                    kwargs = dict(model=model, messages=messages,
                                  temperature=temperature, max_tokens=max_tokens)
                    if tools:
                        kwargs.update(tools=tools, tool_choice="auto")
                    resp = await self._client.chat.completions.create(**kwargs)
                    return resp.choices[0].message
                except Exception as e:          # rate limit, timeout, 5xx, bad tool call
                    last = e
                    log.warning("groq %s attempt %d failed: %s", model, attempt, e)
                    await asyncio.sleep(0.5 * (2 ** attempt))
        raise LLMError(f"all Groq models failed: {last}")


llm = GroqClient()   # shared instance
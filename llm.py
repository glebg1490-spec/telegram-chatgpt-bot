import asyncio
from pathlib import Path

from openai import APIConnectionError, APIStatusError, AsyncOpenAI, RateLimitError


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, api_key: str, default_model: str, max_history: int = 10):
        self.client = AsyncOpenAI(api_key=api_key, timeout=60, max_retries=0)
        self.default_model = default_model
        self.max_history = max_history

    async def chat(
        self,
        history: list[dict[str, str]],
        system_prompt: str | None = None,
        model: str | None = None,
    ) -> str:
        messages = history[-self.max_history * 2 :]
        if system_prompt:
            messages = [{"role": "system", "content": system_prompt}, *messages]

        for attempt in range(3):
            try:
                response = await self.client.chat.completions.create(
                    model=model or self.default_model,
                    messages=messages,
                    max_completion_tokens=700,
                )
                answer = response.choices[0].message.content
                if not answer:
                    raise LLMError("Получен пустой ответ")
                return answer.strip()
            except RateLimitError as error:
                body = error.body if isinstance(error.body, dict) else {}
                details = body.get("error", body) if isinstance(body, dict) else {}
                code = details.get("code") if isinstance(details, dict) else None
                if code == "insufficient_quota":
                    raise LLMError(
                        "На OpenAI API закончилась квота. Проверьте баланс и лимиты проекта."
                    ) from error
                if attempt == 2:
                    raise LLMError(
                        "Слишком много запросов к OpenAI. Попробуйте через минуту."
                    ) from error
                await asyncio.sleep(2**attempt)
            except APIConnectionError as error:
                if attempt == 2:
                    raise LLMError("Сервис временно недоступен. Попробуйте позже.") from error
                await asyncio.sleep(2**attempt)
            except APIStatusError as error:
                raise LLMError(f"Ошибка сервиса: {error.status_code}") from error
        raise LLMError("Не удалось получить ответ")

    async def speech_to_text(self, path: Path) -> str:
        with path.open("rb") as audio:
            result = await self.client.audio.transcriptions.create(model="whisper-1", file=audio)
        return result.text.strip()

    async def text_to_speech(self, text: str) -> bytes:
        response = await self.client.audio.speech.create(
            model="tts-1",
            voice="alloy",
            input=text[:4000],
            response_format="mp3",
        )
        return response.content

    async def close(self) -> None:
        await self.client.close()

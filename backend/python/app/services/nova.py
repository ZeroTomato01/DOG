"""Nova speech-to-text (OpenAI-compatible /audio/transcriptions), called from the backend only."""
import re

import httpx

from app.core.config import Settings


class NovaError(Exception):
    """Failure with a message that is safe to show to the user (never the raw server reply)."""


class NovaNotConfigured(NovaError):
    pass


_HTTP_REASON = {
    400: "check model and audio",
    401: "invalid API key",
    403: "insufficient rights",
    404: "model or endpoint not found",
    429: "rate limit reached",
}


class NovaClient:
    def __init__(self, settings: Settings) -> None:
        self._key = settings.nova_api_key.get_secret_value()
        self._url = settings.nova_base_url.rstrip("/") + "/audio/transcriptions"
        self._model = settings.nova_stt_model
        self._language = settings.nova_language
        self._base = settings.nova_base_url.rstrip("/")
        self._chat_model = settings.nova_chat_model
        self._tts_model, self._tts_voice, self._tts_speed = (
            settings.nova_tts_model, settings.nova_tts_voice, settings.nova_tts_speed)
        self._http: httpx.AsyncClient | None = None

    @property
    def configured(self) -> bool:
        return bool(self._key)

    async def _post(self, url: str, **kwargs) -> httpx.Response:
        if not self.configured:
            raise NovaNotConfigured("Nova API key not set (DOG_NOVA_API_KEY)")
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0), follow_redirects=False)
        try:
            r = await self._http.post(url, headers={"Authorization": "Bearer " + self._key}, **kwargs)
        except httpx.HTTPError:
            raise NovaError("Nova unreachable or too slow") from None
        if r.status_code != 200:  # the raw reply is never passed on: it may contain user input
            raise NovaError(f"Nova: {_HTTP_REASON.get(r.status_code, 'provider error')} (HTTP {r.status_code})")
        return r

    async def transcribe(self, wav: bytes, language: str | None = None) -> str:
        r = await self._post(
            self._url,
            data={"model": self._model, "language": language or self._language, "response_format": "json"},
            files={"file": ("command.wav", wav, "audio/wav")},
        )
        try:
            text = r.json()["text"]
            if not isinstance(text, str):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise NovaError("Nova returned no valid transcription") from None
        return text.strip()

    async def chat(self, messages: list[dict], temperature: float = 0.3, max_tokens: int = 400) -> str:
        """One OpenAI-style chat completion; returns the reply text."""
        r = await self._post(
            self._base + "/chat/completions",
            json={"model": self._chat_model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens},
        )
        try:
            text = r.json()["choices"][0]["message"]["content"]
            if not isinstance(text, str):
                raise ValueError
        except (ValueError, KeyError, IndexError, TypeError):
            raise NovaError("Nova returned no valid reply") from None
        return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()  # some models show their reasoning

    async def speak(self, text: str) -> bytes:
        """Text to speech with the configured voice (Lotte); returns a WAV file."""
        r = await self._post(
            self._base + "/audio/speech",
            json={"model": self._tts_model, "input": text, "voice": self._tts_voice,
                  "response_format": "wav", "speed": self._tts_speed},  # no `language`: Nova rejects it for TTS
        )
        if r.content[:4] != b"RIFF" or r.content[8:12] != b"WAVE":
            raise NovaError("Nova returned no valid audio")
        return r.content

    @property
    def chat_model(self) -> str:
        return self._chat_model

    async def aclose(self) -> None:
        if self._http:
            await self._http.aclose()

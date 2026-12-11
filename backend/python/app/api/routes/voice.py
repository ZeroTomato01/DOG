import array
import io
import logging
import wave
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import select

from app.api.deps import CurrentClient, SessionDep
from app.db.models import MedicationLog
from app.core.config import get_settings
from app.schemas.api import SpeakIn, VoiceAssistantOut, VoiceCommandOut
from app.services.assistant import build_system_prompt
from app.services.medication import AlreadyAnswered, NotFound, respond
from app.services.nova import NovaError, NovaNotConfigured
from app.services.voice import parse_medication_answer

logger = logging.getLogger("dog.voice")
router = APIRouter(prefix="/voice", tags=["voice"])

MAX_BYTES = 1_000_000          # ~30 s of 16 kHz mono 16-bit audio
MIN_SECONDS, MAX_SECONDS = 0.3, 15.0
SILENCE_PEAK = 200             # below this (of 32768) nothing was said; Nova is not called (same as Reva)

Lang = Annotated[Literal["nl", "en"] | None, Query(description="Spoken language; default from settings")]


async def _read_wav(request: Request) -> bytes:
    """Raw `audio/wav` request body, checked before anything is sent to Nova. Audio is never stored."""
    if request.headers.get("content-type", "").split(";")[0].strip() != "audio/wav":
        raise HTTPException(415, "Send the audio as Content-Type: audio/wav (16-bit PCM)")
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        raise HTTPException(413, "Audio too large")
    body = await request.body()
    if len(body) > MAX_BYTES:
        raise HTTPException(413, "Audio too large")
    return body


def _peak(wav: bytes) -> int:
    """Loudest sample of a 16-bit PCM WAV; raises HTTPException if it is not usable."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            if w.getsampwidth() != 2 or not 8000 <= w.getframerate() <= 48000:
                raise ValueError("need 16-bit PCM, 8-48 kHz")
            seconds = w.getnframes() / w.getframerate()
            if not MIN_SECONDS <= seconds <= MAX_SECONDS:
                raise ValueError(f"audio must be {MIN_SECONDS}-{MAX_SECONDS} seconds")
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError, ValueError) as exc:
        raise HTTPException(400, f"Invalid WAV audio: {exc}") from None
    return max(map(abs, array.array("h", frames)), default=0)


async def _transcribe(request: Request, wav: bytes, lang: str | None) -> str:
    try:
        return await request.app.state.nova.transcribe(wav, lang)
    except NovaNotConfigured as exc:
        raise HTTPException(503, str(exc)) from None
    except NovaError as exc:
        raise HTTPException(502, str(exc)) from None


@router.get("/status")
async def voice_status(request: Request) -> dict:
    return {"configured": request.app.state.nova.configured}


@router.post("/transcribe")
async def transcribe(request: Request, client: CurrentClient, lang: Lang = None) -> dict:
    """Speech to text only (for testing the microphone path)."""
    wav = await _read_wav(request)
    if _peak(wav) < SILENCE_PEAK:
        return {"text": ""}
    return {"text": await _transcribe(request, wav, lang)}


@router.post("/command", response_model=VoiceCommandOut)
async def command(
    request: Request,
    session: SessionDep,
    client: CurrentClient,
    context: Annotated[Literal["medication", "none"], Query()] = "medication",
    log_id: Annotated[int | None, Query(description="Dose to answer; default: the oldest pending one")] = None,
    lang: Lang = None,
) -> VoiceCommandOut:
    """Speech -> text (Nova) -> meaning -> action.

    context=medication: "taken" / "not taken" answers the pending dose (log_id or the oldest pending).
    context=none: only returns what was heard and understood.
    """
    wav = await _read_wav(request)
    if _peak(wav) < SILENCE_PEAK:
        return VoiceCommandOut(text="", intent=None, applied=False, reason="no_speech")

    text = await _transcribe(request, wav, lang)
    logger.info("voice command heard %d characters", len(text))  # the text itself is not logged (privacy)
    intent = parse_medication_answer(text) if text else None
    if intent is None:
        return VoiceCommandOut(text=text, intent=None, applied=False, reason="no_speech" if not text else "not_understood")
    if context == "none":
        return VoiceCommandOut(text=text, intent=intent, applied=False)

    if log_id is None:
        log_id = await session.scalar(
            select(MedicationLog.id).where(MedicationLog.client_id == client.id, MedicationLog.status == "pending")
            .order_by(MedicationLog.due_at).limit(1))
        if log_id is None:
            return VoiceCommandOut(text=text, intent=intent, applied=False, reason="no_pending_dose")
    try:
        log = await respond(session, client.id, log_id, intent)
    except NotFound:
        raise HTTPException(404, "Dose not found") from None
    except AlreadyAnswered:
        return VoiceCommandOut(text=text, intent=intent, applied=False, reason="already_answered")

    # Tell the client's other open screens, like an answer given on the WebSocket.
    await request.app.state.hub.send(client.id, {"type": "medication_logged",
                                                 "payload": {"log_id": log.id, "status": log.status}})
    return VoiceCommandOut(text=text, intent=intent, applied=True, log=log)


@router.post("/assistant", response_model=VoiceAssistantOut)
async def assistant(request: Request, session: SessionDep, client: CurrentClient, lang: Lang = None,
                    new_session: Annotated[bool, Query(description="Forget earlier exchanges first")] = False) -> VoiceAssistantOut:
    """Free-form voice command: speech -> text (Nova) -> reply (Nova chat model, system prompt from the prompt file).

    The system prompt is `prompts/voice_assistant.md` (DOG_VOICE_PROMPT_PATH); edit it any time.
    Short memory: the last few exchanges of this client are sent along (see DOG_VOICE_HISTORY_*), forgotten after
    a few idle minutes, on `new_session=true`, on `DELETE /voice/assistant/history` and on logout.
    """
    wav = await _read_wav(request)
    if _peak(wav) < SILENCE_PEAK:
        return VoiceAssistantOut(text="", reply="", reason="no_speech")
    settings = get_settings()
    language = lang or settings.nova_language
    text = (await _transcribe(request, wav, language)).strip()
    if not text:
        return VoiceAssistantOut(text="", reply="", reason="no_speech")
    system = await build_system_prompt(settings.voice_prompt_path, session, client,
                                       request.app.state.alarms.local_now(), language)
    memory = request.app.state.conversations
    history = memory.history(client.id, fresh=new_session)
    try:
        reply = await request.app.state.nova.chat([{"role": "system", "content": system}, *history,
                                                    {"role": "user", "content": text}])
    except NovaNotConfigured as exc:
        raise HTTPException(503, str(exc)) from None
    except NovaError as exc:
        raise HTTPException(502, str(exc)) from None
    memory.add(client.id, text, reply)   # only successful exchanges are remembered
    return VoiceAssistantOut(text=text, reply=reply)


@router.delete("/assistant/history", status_code=204)
async def clear_history(request: Request, client: CurrentClient) -> None:
    """Forget the assistant's short chat memory for this client."""
    request.app.state.conversations.clear(client.id)


@router.post("/speak", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
async def speak(body: SpeakIn, request: Request, client: CurrentClient) -> Response:
    """Text to speech (Nova, voice Lotte). Returns audio/wav."""
    settings = get_settings()
    cache = request.app.state.tts_cache
    key = cache.key(body.text, settings.nova_tts_model, settings.nova_tts_voice, settings.nova_tts_speed)
    wav = cache.get(key)
    hit = wav is not None
    if not hit:
        try:
            wav = await request.app.state.nova.speak(body.text)
        except NovaNotConfigured as exc:
            raise HTTPException(503, str(exc)) from None
        except NovaError as exc:
            raise HTTPException(502, str(exc)) from None
        cache.put(key, wav)
    return Response(content=wav, media_type="audio/wav", headers={"X-TTS-Cache": "hit" if hit else "miss"})

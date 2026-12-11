import io
import math
import struct
import wave

import pytest

from app.services.assistant import Conversations
from app.services.tts_cache import TtsCache
from app.services.nova import NovaError, NovaNotConfigured
from app.services.voice import parse_medication_answer
from tests.test_care import login, make_schedule, tick, tomorrow_at


# ---------- understanding ----------
@pytest.mark.parametrize("text,expected", [
    ("Ja, ik heb ze genomen", "taken"),
    ("ja", "taken"),
    ("Ik heb mijn medicijnen ingenomen.", "taken"),
    ("Ik heb ze geneomen", "taken"),            # transcription typo
    ("Yes, I took them", "taken"),
    ("taken", "taken"),
    ("Nee", "not_taken"),
    ("Nee, nog niet", "not_taken"),
    ("Ik heb ze niet ingenomen", "not_taken"),
    ("Ik ben het vergeten", "not_taken"),
    ("I didn't take them", "not_taken"),
    ("not taken", "not_taken"),
    ("Nee, ik heb ze niet genomen", "not_taken"),
    ("Ik neem ze straks", None),                # postponed
    ("Weet ik niet", None),
    ("Ja nee", None),                           # contradictory
    ("Ik heb ze genomen maar ook niet genomen", None),
    ("", None),
])
def test_parse_medication_answer(text, expected):
    assert parse_medication_answer(text) == expected


# ---------- endpoints (Nova is faked: no network) ----------
def wav_bytes(seconds=1.0, amplitude=8000, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(amplitude * math.sin(2 * math.pi * 440 * i / rate)))
                               for i in range(int(rate * seconds))))
    return buf.getvalue()


class FakeNova:
    def __init__(self, text="", error=None, configured=True, reply="Het is half tien."):
        self.text, self.error, self.configured, self.calls = text, error, configured, []
        self.reply, self.chats = reply, []

    async def speak(self, text):
        self.spoken = getattr(self, "spoken", []) + [text]
        if self.error:
            raise self.error
        return wav_bytes(0.2)

    async def chat(self, messages, temperature=0.3, max_tokens=400):
        self.chats.append(messages)
        if self.error:
            raise self.error
        return self.reply

    async def transcribe(self, wav, language=None):
        self.calls.append(language)
        if self.error:
            raise self.error
        return self.text

    async def aclose(self):
        pass


def say(client, headers, nova, audio=None, ctype="audio/wav", **params):
    client.app.state.nova = nova
    return client.post("/api/voice/command", headers={**headers, "Content-Type": ctype}, params=params,
                       content=audio if audio is not None else wav_bytes())


def setup_pending(client):
    anna, token = login(client)
    make_schedule(client, anna)
    tick(client, tomorrow_at(9, 1))
    return anna, token


def test_voice_taken_answers_the_pending_dose(client):
    anna, token = setup_pending(client)
    with client.websocket_connect(f"/api/ws/client?token={token}") as ws:
        assert ws.receive_json()["type"] == "medication_alarm"
        r = say(client, anna, FakeNova("Ja, ik heb ze genomen"))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["intent"] == "taken" and body["applied"] is True and body["log"]["status"] == "taken"
        assert ws.receive_json()["type"] == "medication_logged"  # other screens are told
    assert client.get("/api/medication-logs", headers=anna).json()[0]["status"] == "taken"


def test_voice_not_taken(client):
    anna, _ = setup_pending(client)
    body = say(client, anna, FakeNova("Nee, nog niet")).json()
    assert body["intent"] == "not_taken" and body["log"]["status"] == "not_taken"


def test_voice_not_understood_leaves_dose_pending(client):
    anna, _ = setup_pending(client)
    body = say(client, anna, FakeNova("mooi weer vandaag")).json()
    assert body["applied"] is False and body["reason"] == "not_understood" and body["text"] == "mooi weer vandaag"
    assert client.get("/api/medication-logs", headers=anna).json()[0]["status"] == "pending"


def test_voice_without_pending_dose_and_already_answered(client):
    anna, _ = login(client)
    assert say(client, anna, FakeNova("ja")).json()["reason"] == "no_pending_dose"
    anna, _ = setup_pending(client)
    log_id = client.get("/api/medication-logs", headers=anna).json()[0]["id"]
    say(client, anna, FakeNova("ja"), log_id=log_id)
    assert say(client, anna, FakeNova("nee"), log_id=log_id).json()["reason"] == "already_answered"


def test_voice_context_none_only_reports(client):
    anna, _ = setup_pending(client)
    body = say(client, anna, FakeNova("ja"), context="none").json()
    assert body["intent"] == "taken" and body["applied"] is False
    assert client.get("/api/medication-logs", headers=anna).json()[0]["status"] == "pending"


def test_silence_does_not_call_nova(client):
    anna, _ = setup_pending(client)
    nova = FakeNova("ja")
    body = say(client, anna, nova, audio=wav_bytes(amplitude=0)).json()
    assert body["reason"] == "no_speech" and nova.calls == []


def test_language_is_passed_on(client):
    anna, _ = setup_pending(client)
    nova = FakeNova("yes")
    say(client, anna, nova, lang="en")
    assert nova.calls == ["en"]


def test_nova_problems_are_reported(client):
    anna, _ = setup_pending(client)
    assert say(client, anna, FakeNova(error=NovaNotConfigured("Nova API key not set"))).status_code == 503
    assert say(client, anna, FakeNova(error=NovaError("Nova unreachable or too slow"))).status_code == 502


def test_bad_audio_and_auth(client):
    anna, _ = setup_pending(client)
    assert say(client, anna, FakeNova("ja"), ctype="text/plain").status_code == 415
    assert say(client, anna, FakeNova("ja"), audio=b"not a wav").status_code == 400
    assert say(client, anna, FakeNova("ja"), audio=wav_bytes(seconds=0.05)).status_code == 400   # too short
    assert say(client, anna, FakeNova("ja"), audio=b"0" * 1_100_000).status_code == 413
    assert client.post("/api/voice/command", headers={"Content-Type": "audio/wav"}, content=wav_bytes()).status_code == 401


def test_voice_status(client):
    client.app.state.nova = FakeNova(configured=False)
    assert client.get("/api/voice/status").json() == {"configured": False}


# ---------- assistant (free-form voice commands) ----------
def ask(client, headers, nova, audio=None, **params):
    client.app.state.nova = nova
    return client.post("/api/voice/assistant", headers={**headers, "Content-Type": "audio/wav"}, params=params,
                       content=audio if audio is not None else wav_bytes())


def test_assistant_answers_with_the_system_prompt(client):
    anna, _ = login(client, "Anna")
    nova = FakeNova("Hoe laat is het?", reply="Het is half tien.")
    r = ask(client, anna, nova, lang="nl")
    assert r.status_code == 200 and r.json() == {"text": "Hoe laat is het?", "reply": "Het is half tien.", "reason": None}
    system, user = nova.chats[0]
    assert system["role"] == "system" and user == {"role": "user", "content": "Hoe laat is het?"}
    assert "Anna" in system["content"] and "Dutch" in system["content"]
    assert "{" not in system["content"] and "<!--" not in system["content"]   # placeholders filled, comment removed


def test_prompt_file_is_editable_without_restart(client, tmp_path):
    from app.core.config import get_settings

    anna, _ = login(client, "Anna")
    prompt = tmp_path / "prompt.md"
    get_settings().voice_prompt_path = prompt
    prompt.write_text("Talk like a pirate to {client_name}.", encoding="utf-8")
    nova = FakeNova("hallo")
    ask(client, anna, nova)
    assert nova.chats[-1][0]["content"] == "Talk like a pirate to Anna."
    prompt.write_text("Be brief with {client_name}.", encoding="utf-8")
    ask(client, anna, nova)
    assert nova.chats[-1][0]["content"] == "Be brief with Anna."
    prompt.unlink()  # missing file -> minimal built-in prompt, no crash
    assert ask(client, anna, nova).status_code == 200
    assert "Anna" in nova.chats[-1][0]["content"]


def test_health_lists_are_only_looked_up_when_the_prompt_asks(client, tmp_path):
    from app.core.config import get_settings

    anna, _ = login(client, "Anna")
    make_schedule(client, anna)
    client.post("/api/exercises", headers=anna, json={"name": "Raise arms", "repetitions": 10})
    prompt = tmp_path / "p.md"
    get_settings().voice_prompt_path = prompt
    nova = FakeNova("hallo")

    prompt.write_text("Hi {client_name}.", encoding="utf-8")
    ask(client, anna, nova)
    assert "Aspirin" not in nova.chats[-1][0]["content"] and "Raise arms" not in nova.chats[-1][0]["content"]

    prompt.write_text("Meds: {medications}. Exercises: {exercises}.", encoding="utf-8")
    ask(client, anna, nova)
    content = nova.chats[-1][0]["content"]
    assert "Aspirin 1 tablet at 09:00" in content and "Raise arms x10" in content


def test_assistant_silence_and_errors(client):
    anna, _ = login(client)
    nova = FakeNova("x")
    assert ask(client, anna, nova, audio=wav_bytes(amplitude=0)).json()["reason"] == "no_speech" and nova.calls == []
    assert ask(client, anna, FakeNova("   ")).json()["reason"] == "no_speech"          # Nova heard nothing
    assert ask(client, anna, FakeNova("hoi", error=NovaNotConfigured("no key"))).status_code == 503
    assert ask(client, anna, FakeNova("hoi", error=NovaError("slow"))).status_code == 502
    assert client.post("/api/voice/assistant", headers={"Content-Type": "audio/wav"}, content=wav_bytes()).status_code == 401


# ---------- text to speech ----------
def test_speak_returns_wav(client):
    anna, _ = login(client)
    nova = FakeNova()
    client.app.state.nova = nova
    r = client.post("/api/voice/speak", headers=anna, json={"text": "  Goedemorgen  "})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"
    assert nova.spoken == ["Goedemorgen"]


def test_speak_validation_auth_and_errors(client):
    anna, _ = login(client)
    client.app.state.nova = FakeNova()
    assert client.post("/api/voice/speak", headers=anna, json={"text": "   "}).status_code == 422
    assert client.post("/api/voice/speak", headers=anna, json={"text": "x" * 1001}).status_code == 422
    assert client.post("/api/voice/speak", json={"text": "hoi"}).status_code == 401
    client.app.state.nova = FakeNova(error=NovaNotConfigured("no key"))
    assert client.post("/api/voice/speak", headers=anna, json={"text": "hoi"}).status_code == 503
    client.app.state.nova = FakeNova(error=NovaError("slow"))
    assert client.post("/api/voice/speak", headers=anna, json={"text": "hoi"}).status_code == 502


def test_nova_client_asks_for_lotte_as_wav():
    """The real NovaClient with a mocked HTTP layer: checks what is sent to Nova."""
    import asyncio
    import httpx
    from app.core.config import Settings
    from app.services.nova import NovaClient

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"] = str(request.url), request.headers["authorization"]
        seen["json"] = __import__("json").loads(request.content)
        return httpx.Response(200, content=wav_bytes(0.1))

    nova = NovaClient(Settings(nova_api_key="secret-key"))
    nova._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    wav = asyncio.run(nova.speak("Hallo"))
    assert wav[:4] == b"RIFF"
    assert seen["url"].endswith("/audio/speech") and seen["auth"] == "Bearer secret-key"
    assert seen["json"] == {"model": "drama-3", "input": "Hallo", "voice": "nl-female-lotte",
                            "response_format": "wav", "speed": 1.0}


# ---------- short voice memory ----------
def test_assistant_remembers_only_a_few_recent_exchanges(client):
    anna, _ = login(client, "Anna")
    nova = FakeNova("vraag", reply="antwoord")
    for _ in range(5):
        assert ask(client, anna, nova).status_code == 200
    assert [len(c) for c in nova.chats] == [2, 4, 6, 8, 8]          # system + up to 3 exchanges + new message
    assert nova.chats[-1][1:3] == [{"role": "user", "content": "vraag"}, {"role": "assistant", "content": "antwoord"}]


def test_memory_reset_options_and_isolation(client):
    anna, _ = login(client, "Anna")
    bob, _ = login(client, "Bob")
    nova = FakeNova("vraag")
    ask(client, anna, nova)
    ask(client, bob, nova)
    assert len(nova.chats[1]) == 2                                   # Bob does not see Anna's chat
    ask(client, anna, nova)
    assert len(nova.chats[2]) == 4
    ask(client, anna, nova, new_session="true")                      # fresh session
    assert len(nova.chats[3]) == 2
    ask(client, anna, nova)
    assert client.delete("/api/voice/assistant/history", headers=anna).status_code == 204
    ask(client, anna, nova)
    assert len(nova.chats[-1]) == 2
    ask(client, anna, nova)
    assert client.post("/api/auth/logout", headers=anna).status_code == 204
    assert client.app.state.conversations.history(1) == [] and client.app.state.conversations.history(2) != []


def test_failed_and_silent_requests_are_not_remembered(client):
    anna, _ = login(client, "Anna")
    ask(client, anna, FakeNova("vraag", error=NovaError("boom")))
    nova = FakeNova("vraag")
    ask(client, anna, nova)
    assert len(nova.chats[0]) == 2


def test_memory_expires_when_idle_and_respects_the_character_cap():
    t = [0.0]
    c = Conversations(turns=3, max_chars=30, idle_s=60, clock=lambda: t[0])
    c.add(1, "a" * 10, "b" * 10)
    c.add(1, "c" * 10, "d" * 10)                                     # 40 chars > 30: oldest pair dropped
    assert [m["content"][0] for m in c.history(1)] == ["c", "d"]
    t[0] = 61
    assert c.history(1) == []
    assert Conversations(turns=0).history(1) == []


# ---------- speech cache ----------
def test_repeated_phrases_are_spoken_once(client):
    anna, _ = login(client)
    nova = FakeNova()
    client.app.state.nova = nova
    say_ = lambda t: client.post("/api/voice/speak", headers=anna, json={"text": t})
    first, second, third = say_("Heb je je medicijn genomen?"), say_("  heb je je  medicijn genomen? "), say_("Iets anders")
    assert [r.headers["x-tts-cache"] for r in (first, second, third)] == ["miss", "hit", "miss"]
    assert second.content == first.content and len(nova.spoken) == 2


def test_failed_speech_is_not_cached(client):
    anna, _ = login(client)
    client.app.state.nova = FakeNova(error=NovaError("slow"))
    assert client.post("/api/voice/speak", headers=anna, json={"text": "hoi"}).status_code == 502
    nova = FakeNova()
    client.app.state.nova = nova
    assert client.post("/api/voice/speak", headers=anna, json={"text": "hoi"}).headers["x-tts-cache"] == "miss"


def test_tts_cache_is_bounded_lru_and_can_be_off():
    c = TtsCache(max_bytes=10)
    k = lambda t: c.key(t, "v")
    c.put(k("a"), b"1234"); c.put(k("b"), b"1234")
    assert c.get(k("a")) == b"1234"                  # touch a: b is now the oldest
    c.put(k("c"), b"1234")
    assert c.get(k("b")) is None and c.get(k("a")) and c.get(k("c"))
    c.put(k("huge"), b"x" * 11)                      # larger than the whole cache: ignored
    assert c.get(k("huge")) is None and len(c) == 2
    assert c.key("x", "nl-a") != c.key("x", "nl-b")  # another voice is another entry
    off = TtsCache(0); off.put(k("a"), b"1"); assert off.get(k("a")) is None

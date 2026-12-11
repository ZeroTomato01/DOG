"""System prompt of the voice assistant: a plain text file the owner can edit at any time."""
import re
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Client, Exercise, MedicationSchedule

DEFAULT_PROMPT = (
    "You are DOG, a friendly voice assistant that helps {client_name} with daily care at home. "
    "Answer in {language}, in one or two short plain sentences. Current time: {now}."
)
LANGUAGES = {"nl": "Dutch", "en": "English"}


def load_template(path: Path) -> str:
    """Re-read on every call so edits apply immediately. Falls back to a minimal prompt if the file is gone."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return DEFAULT_PROMPT
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()  # comments are for the editor, not the model
    return text or DEFAULT_PROMPT


async def build_system_prompt(path: Path, session: AsyncSession, client: Client, now: datetime, lang: str) -> str:
    template = load_template(path)
    values = {
        "client_name": client.name,
        "language": LANGUAGES.get(lang, lang),
        "now": now.strftime("%A %d %B %Y, %H:%M"),  # 24-hour clock
    }
    # Health-related lists are looked up (and sent to Nova) only when the prompt asks for them.
    if "{exercises}" in template:
        rows = (await session.scalars(select(Exercise).where(Exercise.client_id == client.id)
                                      .order_by(Exercise.time_of_day, Exercise.id))).all()
        values["exercises"] = "; ".join(
            f"{e.name} x{e.repetitions}" + (f" at {e.time_of_day}" if e.time_of_day else "") for e in rows) or "none"
    if "{medications}" in template:
        rows = (await session.scalars(select(MedicationSchedule).where(
            MedicationSchedule.client_id == client.id, MedicationSchedule.active.is_(True))
            .order_by(MedicationSchedule.time_of_day))).all()
        values["medications"] = "; ".join(
            f"{m.medication_name} {m.dosage} at {m.time_of_day}".replace("  ", " ") for m in rows) or "none"
    for key, value in values.items():
        template = template.replace("{" + key + "}", value)
    return template


class Conversations:
    """Short in-memory chat history per client for the voice assistant (never stored in the DB).

    Keeps only the last `turns` exchanges, at most `max_chars` characters in total, and forgets everything
    after `idle_s` seconds of silence. A new voice session, logout or restart starts empty.
    """

    def __init__(self, turns: int = 3, max_chars: int = 1200, idle_s: float = 180.0, clock=time.monotonic) -> None:
        self.turns, self.max_chars, self.idle_s, self._clock = turns, max_chars, idle_s, clock
        self._data: dict[int, tuple[float, list[dict]]] = {}

    def history(self, client_id: int, fresh: bool = False) -> list[dict]:
        """Messages to send before the new user message (oldest first)."""
        if fresh:
            self.clear(client_id)
        entry = self._data.get(client_id)
        if not entry:
            return []
        if self._clock() - entry[0] > self.idle_s:
            self.clear(client_id)
            return []
        return list(entry[1])

    def add(self, client_id: int, user: str, reply: str) -> None:
        """Remember one exchange (what was heard and what DOG said back)."""
        if not user.strip() or not reply.strip():
            return
        msgs = self.history(client_id) + [{"role": "user", "content": user}, {"role": "assistant", "content": reply}]
        msgs = msgs[-2 * self.turns:] if self.turns > 0 else []
        while len(msgs) > 2 and sum(len(m["content"]) for m in msgs) > self.max_chars:
            msgs = msgs[2:]                       # drop the oldest exchange as a pair
        self._data[client_id] = (self._clock(), msgs)

    def clear(self, client_id: int) -> None:
        self._data.pop(client_id, None)

"""Voice command understanding: what did the client say?

Ported from the Reva prototype's `herkenOpdracht` (public/app.js): normalise the text, split it into
clauses, match terms with small typo tolerance, and keep negations attached to the word they negate.
Dutch and English. Unclear or contradictory answers return None so the client is asked again.
"""
import re
import unicodedata

# Strong evidence: says what happened with the medicine.
_STRONG_POS = {"ingenomen", "genomen", "gedaan", "taken", "took", "done"}
_STRONG_NEG = {"vergeten", "forgot", "forgotten", "overgeslagen", "skipped", "skip"}
# Verbs that only count when negated ("didn't take", "niet nemen")
_NEG_ONLY_VERBS = {"take", "taking", "nemen", "neem", "nam"}
# Weak evidence: a bare yes/no.
_WEAK_POS = {"ja", "jawel", "jazeker", "yes", "yeah", "yep", "yup"}
_WEAK_NEG = {"nee", "neen", "no", "nope", "nah"}
_NEGATORS = {"niet", "geen", "nooit", "not", "never", "didnt", "dont", "havent", "hasnt", "wasnt", "cant", "wont"}
# Postponing is neither taken nor not taken: ask again.
_DEFERRAL = {"later", "straks", "moment", "minutes", "minuten", "minute", "soon"}


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFD", str(text).casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("'", "").replace("’", "")
    return " ".join(re.sub(r"[^a-z0-9\s]", " ", t).split())


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        nxt = [i + 1]
        for j, cb in enumerate(b):
            nxt.append(min(nxt[j] + 1, row[j + 1] + 1, row[j] + (ca != cb)))
        row = nxt
    return row[-1]


def _in(word: str, terms: set[str]) -> bool:
    """Exact match, or one/two typos for longer words (transcription errors)."""
    if word in terms:
        return True
    if len(word) < 5:
        return False
    tolerance = 2 if len(word) >= 9 else 1
    return any(len(t) >= 5 and _distance(word, t) <= tolerance for t in terms)


def parse_medication_answer(text: str) -> str | None:
    """Return "taken", "not_taken", or None when it cannot be told."""
    clauses = [normalise(c) for c in re.split(r"[.!?;,]|\bmaar\b|\bbut\b", str(text), flags=re.IGNORECASE)]
    strong_pos = strong_neg = weak_pos = weak_neg = 0
    deferral = False

    for clause in filter(None, clauses):
        words = clause.split()
        if "nog niet" in clause or "not yet" in clause:
            strong_neg += 1
        elif any(w in _DEFERRAL for w in words):
            deferral = True
        for i, w in enumerate(words):
            negated = any(x in _NEGATORS for x in words[max(0, i - 4):i]) or \
                      any(x in _NEGATORS for x in words[i + 1:i + 3])
            if _in(w, _STRONG_POS):
                strong_neg, strong_pos = (strong_neg + 1, strong_pos) if negated else (strong_neg, strong_pos + 1)
            elif _in(w, _STRONG_NEG):
                strong_neg += 1
            elif w in _NEG_ONLY_VERBS:
                strong_neg += 1 if negated else 0
            elif w in _WEAK_POS:
                weak_pos += 1
            elif w in _WEAK_NEG:
                weak_neg += 1

    if strong_pos and strong_neg:
        return None
    if strong_pos:
        return None if deferral else "taken"
    if strong_neg:
        return "not_taken"
    if deferral:
        return None
    if weak_pos and weak_neg:
        return None
    if weak_pos:
        return "taken"
    if weak_neg:
        return "not_taken"
    return None

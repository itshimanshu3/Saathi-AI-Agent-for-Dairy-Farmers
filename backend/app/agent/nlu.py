"""Offline natural-language understanding for Hinglish / Hindi farmer messages.

Deterministic and explainable: regex lexicon + fuzzy animal-name matching. Used by the
offline supervisor and as the reference extractor in the evaluation harness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.agent import lexicon as L
from app.models import Animal
from app.services.herd import match_animals

NUM_RX = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2})?)(?![\d.])")
SPLIT_RX = re.compile(r"\s*(?:,|;|\baur\b|\bor\b|\band\b|\btatha\b|और|\|)\s*", re.IGNORECASE)


@dataclass
class Parsed:
    text: str
    intent: str
    animals: list[Animal] = field(default_factory=list)
    records: list[dict] = field(default_factory=list)  # proposed writes (milk etc.)
    symptoms: list[str] = field(default_factory=list)
    vaccines: list[str] = field(default_factory=list)
    is_question: bool = False
    all_animals: bool = False
    event_date: date | None = None
    period: tuple[date, date] | None = None
    entities: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {"intent": self.intent, "animals": [a.name for a in self.animals], "records": self.records,
                "symptoms": self.symptoms, "vaccines": self.vaccines, "is_question": self.is_question,
                "event_date": self.event_date.isoformat() if self.event_date else None,
                "period": [p.isoformat() for p in self.period] if self.period else None,
                "entities": self.entities, "notes": self.notes}


def normalize(text: str) -> str:
    t = text.translate(L.HINDI_DIGITS)
    t = t.replace("।", ".").replace("’", "'")
    return re.sub(r"\s+", " ", t).strip()


def _has(rx: str, text: str) -> bool:
    return re.search(rx, text, re.IGNORECASE) is not None


# ------------------------------------------------------------------ numbers
def parse_quantities(text: str, require_unit: bool) -> list[tuple[float, int]]:
    """Return (value, position) for milk quantities found in ``text``."""
    t = text.lower()
    out: list[tuple[float, int]] = []
    taken: list[tuple[int, int]] = []
    # "6-6 litre" -> 6 each
    for m in re.finditer(rf"(\d{{1,2}}(?:\.\d+)?)\s*-\s*\1\s*{L.UNIT_RX}", t):
        out.append((float(m.group(1)), m.start()))
        taken.append(m.span())
    # fraction words: dedh / dhai litre
    for w, v in L.FRACTION_WORDS.items():
        for m in re.finditer(rf"(?<!\w){re.escape(w)}\s*{L.UNIT_RX}", t):
            out.append((v, m.start()))
            taken.append(m.span())
    # modifiers: saadhe 6, sava 5, paune 7 (digits or words)
    for w, delta in L.PREFIX_MODIFIERS.items():
        for m in re.finditer(rf"(?<!\w){re.escape(w)}\s+(\d{{1,2}}|[^\s\d]+)", t):
            base = _word_or_digit(m.group(1))
            if base is not None:
                out.append((base + delta, m.start()))
                taken.append(m.span())
    for m in NUM_RX.finditer(t):
        if any(s <= m.start() < e for s, e in taken):
            continue
        after = t[m.end(): m.end() + 10]
        before = t[max(0, m.start() - 8): m.start()]
        if re.match(r"\s*(?:%|tarikh|tareekh|din|hafte|mahine|baje|baj|bje|saal|month|day|गते|तारीख|दिन)", after):
            continue
        if re.search(r"(fat|snf|फैट)\s*[:=]?\s*$", before):
            continue
        if re.match(rf"\s*{L.UNIT_RX}", after) or not require_unit:
            out.append((float(m.group(1)), m.start()))
    for w, v in L.NUMBER_WORDS.items():
        for m in re.finditer(rf"(?<!\w){re.escape(w)}\s*{L.UNIT_RX}", t):
            if not any(s <= m.start() < e for s, e in taken):
                out.append((float(v), m.start()))
    out.sort(key=lambda x: x[1])
    return out


def _word_or_digit(tok: str) -> float | None:
    if tok.isdigit():
        return float(tok)
    return float(L.NUMBER_WORDS[tok]) if tok in L.NUMBER_WORDS else None


def parse_fat_snf(text: str) -> tuple[float | None, float | None]:
    fat = re.search(r"(?:fat|फैट)\s*[:=]?\s*(\d{1,2}(?:\.\d+)?)", text, re.IGNORECASE)
    snf = re.search(r"(?:snf|एसएनएफ)\s*[:=]?\s*(\d{1,2}(?:\.\d+)?)", text, re.IGNORECASE)
    f = float(fat.group(1)) if fat else None
    s = float(snf.group(1)) if snf else None
    if f is not None and not 2 <= f <= 12:
        f = None
    if s is not None and not 6 <= s <= 12:
        s = None
    return f, s


def parse_session(text: str) -> str | None:
    m_pos = [m.start() for m in re.finditer(L.SESSION_MORNING, text, re.IGNORECASE)]
    e_pos = [m.start() for m in re.finditer(L.SESSION_EVENING, text, re.IGNORECASE)]
    if m_pos and not e_pos:
        return "morning"
    if e_pos and not m_pos:
        return "evening"
    if m_pos and e_pos:
        return "both"
    return None


def parse_date(text: str, today: date, past_context: bool = True) -> date | None:
    t = text.lower()
    m = re.search(r"(\d{1,2})\s*(?:din|days?|दिन)\s*(?:pehle|pahle|ago|पहले)", t)
    if m:
        return today - timedelta(days=int(m.group(1)))
    if re.search(L.DAY_BEFORE, t):
        return today - timedelta(days=2) if past_context else today + timedelta(days=2)
    if re.search(L.YESTERDAY, t) and not re.search(r"kal\s*se", t):
        return today - timedelta(days=1) if past_context else today + timedelta(days=1)
    if re.search(L.TODAY, t):
        return today
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t) or re.search(r"\b(\d{1,2})-(\d{1,2})-(\d{2,4})\b", t)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else today.year
        y = y + 2000 if y < 100 else y
        try:
            cand = date(y, mo, d)
            if not m.group(3) and cand > today + timedelta(days=1):
                cand = date(y - 1, mo, d)
            return cand
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})\s*(?:tarikh|tareekh|तारीख)", t)
    if m:
        d = int(m.group(1))
        try:
            cand = today.replace(day=d)
        except ValueError:
            return None
        if cand > today:
            prev = (today.replace(day=1) - timedelta(days=1))
            try:
                cand = prev.replace(day=d)
            except ValueError:
                return None
        return cand
    return None


def parse_period(text: str, today: date) -> tuple[date, date] | None:
    t = text.lower()
    if re.search(r"pichh?le\s*(hafte|week|saptah)|last\s*week|पिछले हफ्ते", t):
        end = today - timedelta(days=today.weekday() + 1)
        return end - timedelta(days=6), end
    if re.search(r"(is|iss)\s*(hafte|week)|this\s*week|7\s*din|saat\s*din|इस हफ्ते|हफ्ते", t):
        return today - timedelta(days=6), today
    if re.search(r"pichh?le\s*(mahine|month)|last\s*month|पिछले महीने", t):
        first_this = today.replace(day=1)
        end = first_this - timedelta(days=1)
        return end.replace(day=1), end
    if re.search(r"(is|iss)\s*(mahine|month)|this\s*month|महीने|mahine", t):
        return today.replace(day=1), today
    m = re.search(r"(\d{1,2})\s*(?:din|days|दिन)", t)
    if m:
        n = max(1, min(int(m.group(1)), 365))
        return today - timedelta(days=n - 1), today
    if re.search(L.YESTERDAY, t):
        return today - timedelta(days=1), today - timedelta(days=1)
    if re.search(L.TODAY, t):
        return today, today
    return None


# Hindi spellings vary in small marks: drop the nukta dot (ख़ -> ख) and read chandrabindu as anusvara (ँ -> ं).
_HINDI_MARKS = str.maketrans({"\u093c": None, "\u0901": "\u0902"})
_WORD_RX = re.compile(r"[a-z]+|[\u0900-\u0963\u0966-\u097f]+")  # Latin words, or Devanagari words without the danda


def _typos(a: str, b: str) -> int:
    """Edits needed to turn a into b: a letter added, dropped, changed, or two neighbours swapped."""
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def typo_symptoms(text: str) -> list[str]:
    """Symptoms named by a misspelt word, e.g. "bhkhar" or "fevr" for fever, "बूखार" for बुखार.

    Careful on purpose: the word must start with the same letter, be at least 4 letters long, be one typo away
    (two for words of 10+ letters), and not be a real word on the stop list ("never" is not "fever").
    """
    found: list[str] = []
    for tok in _WORD_RX.findall(text.lower().translate(_HINDI_MARKS)):
        if len(tok) < 4 or tok in L.TYPO_STOPWORDS:
            continue
        for word, key in L.TYPO_SYMPTOM_WORDS.items():
            if key in found or word[0] != tok[0]:
                continue
            limit = 2 if len(word) >= 10 else 1
            if abs(len(word) - len(tok)) <= limit and _typos(tok, word) <= limit:
                found.append(key)
    return found


def detect_symptoms(text: str) -> list[str]:
    text = text.replace("\u0901", "\u0902")  # साँस -> सांस: the patterns are written with anusvara
    text = L.NEGATED_SIGN_RX.sub(" ", text)  # "breathing is normal", "no fever", "bukhar nahi hai" are not symptoms
    found = [k for k, rx in L.COMPILED_SYMPTOMS.items() if rx.search(text)]
    found += [k for k in typo_symptoms(text) if k not in found]
    if "high_fever" in found and "fever" not in found:
        found.append("fever")
    # "reduced milk" phrasing overlaps with "milk clots" (e.g. "doodh mein pani") - keep both.
    return found


DURATION_RX = re.compile(r"(\d+\s*(din|dino|दिन)|kal|parso|parson|hafte|hafta|week|aaj\s*subah|subah|aaj|abhi|कल|परसों|आज)\s*(se|से)\b|"
                         r"\b(since|for)\s+(the\s+)?(last\s+|past\s+)?(\d+\s+days?|(two|three|four|five|six|seven|few|many|several)\s+days|"
                         r"a\s+week|\d+\s+weeks?|yesterday|last\s+night|this\s+morning|today|this\s+evening|an?\s+hours?|\d+\s+hours?|few\s+hours)\b",
                         re.IGNORECASE)


def parse_duration(text: str) -> str | None:
    """'2 din se' / 'kal se' -> 'long' (over a day); 'aaj subah se' -> 'short'."""
    m = DURATION_RX.search(text)
    if not m:
        return None
    w = (m.group(1) or m.group(0)).lower()
    if not m.group(1):  # English: "since yesterday", "for 3 days" -> long; "since this morning", "for 2 hours" -> short
        return "short" if re.search(r"today|this\s+(morning|evening)|hours?", w) else "long"
    num = re.match(r"\d+", w)
    if num:
        return "long" if int(num.group(0)) >= 1 else "short"
    return "long" if re.search(r"kal|parso|parson|hafte|hafta|week|कल|परसों", w) else "short"


def detect_vaccines(text: str) -> list[str]:
    return [code for code, rx in L.VACCINE_WORDS.items() if re.search(rx, text, re.IGNORECASE)]


ALL_ANIMALS_RX = r"\bsab(hi|ko|ki|ke)?\b|saari|saare|sabhi|all|सब|सभी|saare\s*pashu|sab\s*(gaay|bhains|pashu|janwar)"


# ------------------------------------------------------------------ main entry
def parse(text: str, animals: list[Animal], today: date, now_hour: int = 9) -> Parsed:
    raw = text
    t = normalize(text)
    tl = t.lower()
    mentioned = [a for a, _, _ in match_animals(animals, t)]
    symptoms = detect_symptoms(t)
    dur = parse_duration(t) if symptoms else None
    if dur == "long":
        symptoms.append("duration_over_1_day")
    elif dur == "short" and "not_eating" in symptoms:
        symptoms.append("not_eating_short")
    is_question = _has(L.QUESTION_RX, tl)
    p = Parsed(text=raw, intent="unknown", animals=mentioned, symptoms=symptoms, is_question=is_question)
    p.vaccines = detect_vaccines(t)
    p.all_animals = _has(ALL_ANIMALS_RX, tl)

    if L.MEDICINE_REQUEST_RX.search(t):
        p.intent = "medicine_request"
        return p

    rem = re.search(L.REMEMBER_RX, t, re.IGNORECASE)
    if rem and mentioned:
        p.intent = "remember_note"
        note = re.sub(L.REMEMBER_RX, "", t, flags=re.IGNORECASE)
        note = re.sub(r"^\W+|\W+$", "", note)
        note = re.sub(r"^(ki|ke|that|कि)\s+", "", note, flags=re.IGNORECASE)
        p.entities["note"] = note or t
        return p

    serious = [s for s in symptoms if s not in ("after_calving", "reduced_milk", "no_heat", "repeat_breeding")]
    has_unit_qty = bool(parse_quantities(t, require_unit=True))
    bare_qty = [v for v, _ in parse_quantities(t, require_unit=False) if 0.2 <= v <= 40]
    milkish = _has(L.MILK_RX, tl) or has_unit_qty or _has(r"\bdiya\b|\bdiyaa\b|\bdi\b|दिया|दी", tl) \
        or (bool(bare_qty) and parse_session(t) is not None and not symptoms)
    question_about_milk = is_question and _has(L.MILK_RX, tl) and not has_unit_qty
    relative_drop = _has(rf"(?<![a-z]){L.UNIT_RX}\s*(kam|ghat|कम)\b", tl)  # "dedh litre kam diya" = 1.5 L *less* (not "will Kamdhenu")
    if relative_drop and "reduced_milk" not in symptoms:
        symptoms.append("reduced_milk")

    # 1. explicit events (past tense statements)
    if mentioned and not serious and not is_question and "repeat_breeding" not in symptoms:
        if _has(L.CALVING_EVENT_RX, tl):
            p.intent, p.event_date = "log_calving", parse_date(t, today) or today
            return p
        if _has(L.PREG_NEGATIVE_RX, tl):
            p.intent, p.event_date = "log_pregnancy", parse_date(t, today) or today
            p.entities["positive"] = False
            return p
        if _has(L.PREG_POSITIVE_RX, tl):
            p.intent, p.event_date = "log_pregnancy", parse_date(t, today) or today
            p.entities["positive"] = True
            return p
        if _has(L.INSEMINATION_RX, tl):
            p.intent, p.event_date = "log_insemination", parse_date(t, today) or today
            p.entities["method"] = "natural" if _has(r"saa?nd|bull|सांड", tl) else "AI"
            return p
        if _has(L.HEAT_EVENT_RX, tl) and not _has(r"kab|कब", tl):
            p.intent, p.event_date = "log_heat", parse_date(t, today) or today
            p.entities["session"] = parse_session(t) or ("morning" if now_hour < 14 else "evening")
            return p
        if _has(L.TREATMENT_EVENT_RX, tl):
            p.intent, p.event_date = "log_treatment", parse_date(t, today) or today
            p.entities["condition"] = raw.strip()[:120]
            return p
    if (p.vaccines or _has(r"tee?ka|tika|टीका|vaccin|deworm", tl)) and _has(L.VACCINE_DONE_RX, tl) \
            and not is_question and (mentioned or p.all_animals) and not serious:
        p.intent, p.event_date = "log_vaccination", parse_date(t, today) or today
        if not p.vaccines:
            p.notes.append("vaccine_unknown")
        return p

    # 2. milk logging
    if mentioned and milkish and not question_about_milk and not is_question and not serious and not relative_drop:
        recs = extract_milk_records(t, animals, today, now_hour)
        if recs:
            p.intent, p.records = "log_milk", recs
            p.event_date = date.fromisoformat(recs[0]["date"])
            if "reduced_milk" in symptoms:
                p.notes.append("farmer_says_milk_low")
            return p

    # 3. health (a question about a disease with no animal named is a knowledge question)
    if symptoms and (mentioned or not is_question):
        p.intent = "health_symptom"
        return p
    # 3b. safety net: clearly a health complaint, but no symptom we recognise
    if not symptoms and not is_question and _has(L.HEALTH_CUE_RX, tl) and (mentioned or _has(L.ANIMAL_WORD_RX, tl)):
        p.symptoms = symptoms = ["unclear_complaint"]
        p.intent = "health_symptom"
        p.notes.append("unrecognised_health_complaint")
        return p

    # 4. queries
    for intent in ("weather_query", "scheme_query", "earnings_query", "ration_query", "breeding_query", "vaccine_query"):
        if _has(L.INTENT_KEYWORDS[intent], tl):
            p.intent = intent
            p.period = parse_period(t, today)
            return p
    if symptoms and is_question:
        p.intent = "vet_knowledge_query"
        return p
    if _has(L.MILK_RX, tl) and (is_question or _has(r"hisab|hisaab|report|record|total|kul", tl)):
        p.intent = "milk_query"
        p.period = parse_period(t, today) or (today - timedelta(days=6), today)
        return p
    if _has(L.INTENT_KEYWORDS["herd_overview"], tl):
        p.intent = "herd_overview"
        return p
    if mentioned and (is_question or _has(r"jaankari|jankari|haal|details|info|जानकारी|हाल|tell\s+me\s+about|\babout\b|\bstatus\b|\bupdate\b", tl)):
        p.intent = "animal_info"
        return p
    if _has(L.INTENT_KEYWORDS["vet_knowledge_query"], tl):
        p.intent = "vet_knowledge_query"
        return p
    if _has(L.GREETING_RX, tl):
        p.intent = "greeting"
        return p
    if _has(L.HELP_RX, tl):
        p.intent = "help"
        return p
    if mentioned and has_unit_qty:  # e.g. "Gauri 6 litre?" with a stray question mark
        recs = extract_milk_records(t, animals, today, now_hour)
        if recs:
            p.intent, p.records = "log_milk", recs
            return p
    p.intent = "knowledge_fallback" if len(tl.split()) >= 3 else "unknown"
    return p


def extract_milk_records(text: str, animals: list[Animal], today: date, now_hour: int = 9) -> list[dict]:
    """Split a message into segments and pull (animal, session, litres) from each."""
    d = parse_date(text, today) or today
    global_session = parse_session(text)
    fat, snf = parse_fat_snf(text)
    resp = _respectively(text, animals, d, global_session, fat, snf)
    if resp:
        return resp
    segments = [s for s in SPLIT_RX.split(text) if s and s.strip()]
    records: list[dict] = []
    cur_animals: list[Animal] = []
    pending: list[Animal] = []
    cur_session = global_session if global_session in ("morning", "evening") else None
    for seg in segments:
        seg_animals = [a for a, _, _ in match_animals(animals, seg)]
        seg_session = parse_session(seg)
        if seg_session in ("morning", "evening"):
            cur_session = seg_session
        qtys = parse_quantities(seg, require_unit=False)
        qtys = [(v, pos) for v, pos in qtys if 0.2 <= v <= 40]
        if seg_animals and not qtys:
            pending.extend(seg_animals)
            cur_animals = seg_animals
            continue
        if seg_animals:
            cur_animals = seg_animals
        targets = (pending + seg_animals) if pending else (seg_animals or cur_animals)
        each = bool(re.search(r"(\d+(?:\.\d+)?)\s*-\s*\1|dono|donon|sab(ne|ko)|दोनों|each|har\s*ek", seg, re.IGNORECASE))
        if not qtys or not targets:
            continue
        if len(targets) > 1 and len(qtys) == 1 and each:
            for a in targets:
                records.append(_rec(a, d, cur_session, qtys[0][0], fat, snf))
        elif len(targets) == len(qtys):
            for a, (v, _) in zip(targets, qtys, strict=True):
                records.append(_rec(a, d, cur_session, v, fat, snf))
        elif len(targets) == 1 and len(qtys) == 2 and global_session == "both":
            m_first = re.search(L.SESSION_MORNING, seg, re.IGNORECASE)
            e_first = re.search(L.SESSION_EVENING, seg, re.IGNORECASE)
            order = ["morning", "evening"] if (m_first and (not e_first or m_first.start() < e_first.start())) else ["evening", "morning"]
            for (v, _), s in zip(qtys, order, strict=True):
                records.append(_rec(targets[0], d, s, v, fat, snf))
        else:
            records.append(_rec(targets[-1], d, cur_session, qtys[-1][0], fat, snf))
        pending = []
    # fill unknown sessions from the clock (confirmation lets the farmer correct it)
    for r in records:
        if r["session"] is None:
            r["session"] = "morning" if now_hour < 14 else "evening"
            r["session_inferred"] = True
    # de-duplicate (animal, session) keeping the last value mentioned
    uniq: dict[tuple, dict] = {}
    for r in records:
        uniq[(r["animal_id"], r["session"])] = r
    return list(uniq.values())


def _respectively(text: str, animals: list[Animal], d: date, session: str | None, fat, snf) -> list[dict] | None:
    """All names first, then the same number of quantities: "Lakshmi aur Nandini ne subah 4 aur 3 litre"."""
    if session not in ("morning", "evening"):
        return None
    found = match_animals(animals, text)
    qtys = sorted((pos, v) for v, pos in parse_quantities(text, require_unit=False) if 0.2 <= v <= 40)
    if len(found) < 2 or len(found) != len(qtys):
        return None
    if max(p for _, _, p in found) >= min(p for p, _ in qtys):
        return None
    if re.search(r"(\d+(?:\.\d+)?)\s*-\s*\1", text):
        return None
    out = [_rec(a, d, session, v, fat, snf) for (a, _, _), (_, v) in zip(found, qtys, strict=True)]
    return out


def _rec(a: Animal, d: date, session: str | None, litres: float, fat: float | None, snf: float | None) -> dict:
    return {"type": "milk", "animal_id": a.id, "animal_name": a.name, "date": d.isoformat(), "session": session,
            "litres": round(litres, 2), "fat_pct": fat, "snf_pct": snf}

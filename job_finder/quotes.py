"""Checks of the model's quotes (spec section 27.2): the model copies the ad's words for every fact, the program checks
that they are the ad's and reads from them what matters, without trusting the model's own conclusion."""
import difflib
import re

RANKS = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "NATIVE": 7}
# The level an ad's words mean, checked in this order (a CEFR code wins over all of them)
LEVEL_WORDS = [("NATIVE", r"native|mother tongue|rodil\w*|mateřsk\w*|materinsk\w*"),
               ("B1", r"mírně pokročil\w*|mierne pokročil\w*|středně pokročil\w*|stredne pokročil\w*"),
               ("B2", r"upper[- ]intermediate"),
               ("C1", r"výborn\w*|plynul\w*|perfektn\w*|fluent\w*|excellent|výtečn\w*"),
               ("B2", r"velmi dobr\w*|very good|pokročil\w*|aktivn\w*|advanced|proficien\w*|strong|good command"),
               ("B1", r"intermediate|komunikativn\w*|komunikačn\w*|communicat\w*|dobr\w*|good|working|"
                      r"technick\w*|technical"),
               ("A2", r"základ\w*|basic|elementary")]
# A language as the ad writes it: its name in English or the stem of its Czech and Slovak forms ("českého jazyka")
LANGUAGE_STEMS = {"Czech": r"czech|česk|češtin", "Slovak": r"slovak|slovensk|slovenčin|slovenštin",
                  "English": r"english|anglick|angličtin|anglictin", "German": r"german|deutsch|německ|nemeck|němčin",
                  "Polish": r"polish|polsk|polštin", "Russian": r"russian|rusk|ruštin",
                  "Ukrainian": r"ukrain|ukrajin", "French": r"french|francouz|francúz",
                  "Spanish": r"spanish|španěl|španiel", "Italian": r"italian|italsk|italštin|taliansk"}
# An advantage, not a requirement: whole words ("zvýhodněné sazby" is no "výhodou")
WELCOMED = re.compile(r"\b(?:výhod\w*|advantage\w*|a plus|nice[- ]to[- ]have|preferred|welcome\w*|vítan\w*|uvítáme|"
                      r"ocení\w*|bonus\w*|není podmínkou|nie je podmienkou|not required|not essential|optional)",
                      re.IGNORECASE)
CZECH_ONLY = re.compile(r"[ěřů]", re.IGNORECASE)  # letters Czech has and Slovak and English don't
YEARS = re.compile(r"(\d+)\s*\+?\s*(?:[-–]\s*\d+\s*)?(?:years?|yrs|let\b|roky|roků|rok\b|rokov|roka)", re.IGNORECASE)
ELISION = re.compile(r"\s*(?:\.\.\.|…)\s*")
SIMILAR_ENOUGH = 0.85  # a typo or two in a copied sentence


def norm(text: str) -> str:
    """The text as words: lower case, one space, no bullets or bold marks, plain quotes and dashes ("Â" is a broken
    no-break space); "#" stays, it is part of "C#"."""
    text = str(text or "").replace("Â", " ").replace("\xa0", " ").replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"').replace("„", '"').replace("–", "-").replace("—", "-")
    text = re.sub(r"[•·*_`]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _part_found(part: str, text: str) -> bool:
    if part in text:
        return True
    m = difflib.SequenceMatcher(None, part, text, autojunk=False).find_longest_match(0, len(part), 0, len(text))
    start = max(0, m.b - m.a - 5)
    window = text[start:start + len(part) + 10]
    return difflib.SequenceMatcher(None, part, window, autojunk=False).ratio() >= SIMILAR_ENOUGH


def found(quote: str, text: str) -> bool:
    """Whether the quote is the text's own words: exactly, or with a typo; "A … B" — each part. A quote of one or
    two characters ("C#", "R") has to be a whole word of the text."""
    plain = norm(text)
    whole = norm(quote)
    if 0 < len(whole) < 3:
        return bool(re.search(rf"(?<![\w#+]){re.escape(whole)}(?![\w#+])", plain))
    parts = [part for part in ELISION.split(whole) if len(part) >= 3]
    return bool(parts) and all(_part_found(part, plain) for part in parts)


def sentence(quote: str, text: str) -> str:
    """The sentence of the text the quote is from, within its own line (a bullet is a sentence); the quote itself
    when the text doesn't have it word for word."""
    start = norm(ELISION.split(str(quote or ""))[0])[:40]
    for line in str(text or "").splitlines():
        line = norm(line)
        at = line.find(start) if start else -1
        if at >= 0:
            left = max(line.rfind(mark, 0, at) for mark in ".;!?") + 1
            rights = [i for i in (line.find(mark, at + len(start)) for mark in ".;!?") if i != -1]
            return line[left:min(rights) if rights else len(line)]
    return norm(quote)


def required(quote: str, text: str) -> bool:
    """Whether the ad requires what the quote says: not when its sentence calls it an advantage. Only the quote's own
    line counts, so the next bullet's "výhodou" is not this one's."""
    return not WELCOMED.search(sentence(quote, text))


def level(quote: str) -> str | None:
    """The level the quote's own words mean; None when they name none (the model's level is only its guess: it
    writes "native" where the ad says nothing)."""
    code = re.search(r"\b([ABC][12])\b", str(quote or ""))
    if code:
        return code.group(1)
    for name, words in LEVEL_WORDS:
        if re.search(rf"\b(?:{words})", str(quote or ""), re.IGNORECASE):
            return name
    return None


def language(text: str) -> str | None:
    """The spoken language a text names, in any of its forms."""
    return next((name for name, stems in LANGUAGE_STEMS.items() if re.search(stems, str(text or ""), re.IGNORECASE)),
                None)


def in_czech(text: str) -> bool:
    """Whether a text is written in Czech: at least ten of the letters only Czech has."""
    return len(CZECH_ONLY.findall(str(text or ""))) >= 10


def years(quote: str) -> int | None:
    """The years of experience a quote asks for: the first number of "3+ years", "3–5 let"."""
    found_years = YEARS.search(str(quote or ""))
    return int(found_years.group(1)) if found_years else None

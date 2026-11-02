"""Facts and verdicts (spec sections 20.3, 21, 23). The program finds the technologies an ad names (the skills
dictionary, strict patterns) and hands them to the model with the ad; the model takes the facts out of the ad
without seeing the CV; the program matches the requirements with the CV, compares the rest with the candidate's
profile and decides: Strong fit, Worth a try, Stretch, Out of reach or Other area. The model doesn't judge: a small
local model reads well and judges badly, and with the CV in front of it lists what the candidate has."""
import functools
import re

from job_finder import insights, settings
from job_finder.settings import EDUCATION, EXPERIENCE, LEVELS, Settings
from job_finder.sources import Job, juniorguru_place

FAMILIES = [{"JavaScript", "TypeScript"}]  # in the main-language check one counts for the other
LANGUAGES = set(settings.PROGRAMMING_LANGUAGES)

STRONG, WORTH, STRETCH, OUT, OTHER = "Strong fit", "Worth a try", "Stretch", "Out of reach", "Other area"
MATCH = {"yes": 1.0, "similar": 0.7, "no": 0.0}  # the share of a skill the candidate gets
MUST_PART = 0.8  # the must-haves' part of the share; nice-to-haves give the rest, a bonus that never sinks a job
FEW_MUST = 3  # fewer must-haves than this: too little to call a job a strong fit (spec section 23)
DEGREES = ["none", "bachelor", "master", "phd"]  # the lowest first
DEGREE_NAMES = {"bachelor": "Bachelor's degree", "master": "Master's degree", "phd": "PhD"}
EDUCATION_RANK = {"none": 0, "studying": 0.5, "bachelor": 1, "master": 2, "phd": 3}
# A degree counts only if the ad itself names one of its level: the model may add one the ad doesn't ask for
DEGREE_WORDS = {
    "phd": r"ph\.?\s?d|doctor\w*|doktor\w*",
    "master": r"master\w*|\bmsc\b|m\.sc|\bms\b|\bm\.s\.|magist\w*|\bing\.|inženýr\w*|postgraduate|graduate degree",
    "bachelor": r"bachelor\w*|\bbsc\b|b\.sc|\bbs\b|bakal\w*|degree|universit\w*|college|vysokoškol\w*|\bvš\b",
}
EXPERIENCE_YEARS = {"none": 0, "under1": 0.5, "1-2": 2, "3-5": 5, "5plus": 10}
LEVEL_RANK = {level: rank for rank, level in enumerate(LEVELS)}  # intern 0 … lead 4
# The level a title names, outside its parentheses ("Junior Developer (Mid/Senior welcome)" is junior)
TITLE_LEVELS = [(r"intern\w*|trainee|praktikant\w*|stáž\w*|student\w*", 0), (r"junior|jr", 1),
                (r"medior|mid-level|mid|regular", 2), (r"senior|sr", 3),
                (r"lead|principal|staff|head of|director|architect|vice president|vp|chief", 4)]
RANKS = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "NATIVE": 7}
FINE_PLACES = r"europe\w*|\beu\b|\bcet\b|\bcest\b|czech\w*|česk\w*|worldwide|anywhere|global\w*|emea"
YEARS = re.compile(r"(\d+)\s*\+?\s*(?:[-–]\s*\d+\s*)?(?:years?|yrs|let\b|roky|roků|rok\b)", re.IGNORECASE)
SOFT_SKILLS = re.compile(
    r"communicat\w*|teamwork|team player|collaborat\w*|leadership|mentoring|responsib\w*|self[- ]?organi[sz]\w*|"
    r"proactiv\w*|curio\w*|motivat\w*|problem[- ]solving|analytical\s+(?:thinking|mindset|skills)|detail[- ]oriented|"
    r"attention to detail|willing\w*|eager\w*|learn\w*\s+(?:ability|quickly|fast)|fast learn\w*|ambiguity|"
    r"independen\w*|sharing knowledge|interest in|passion\w*|attitude|flexib\w*|creativ\w*|soft skills|mindset|"
    r"abilit(?:y|ies) to|able to|desire|eye for|multitask\w*|ownership|intuition|track record|proven|explain\w*|"
    r"enthusias\w*|self-starter|\bdrive\b|thinking|presentation|negotiat\w*|(?:user|customer|business) needs|"
    r"instincts?", re.IGNORECASE)
# How an ad writes a spoken language: the language's own forms, not the country's ("v Německu" is not German)
LANGUAGE_WORDS = {
    "English": r"english|angličtin\w*|anglicky|anglick\w*", "Czech": r"czech(?!\s+republic)(?!ia)|češtin\w*|česky",
    "Slovak": r"slovak(?!ia)\w*|slovenštin\w*|slovensky", "German": r"german(?!y)|deutsch|němčin\w*|německy",
    "Polish": r"polish|polštin\w*|polsky", "Russian": r"russian|ruštin\w*|rusky",
    "Ukrainian": r"ukrainian|ukrajinštin\w*",
    "French": r"french|francouzštin\w*|francouzsky", "Spanish": r"spanish|španělštin\w*|španělsky",
    "Italian": r"italian|italštin\w*|italsky",
}
TWINS = {"Czech": "Slovak", "Slovak": "Czech"}  # one understands the other: either counts for both
# The level an ad's words next to a language mean (a CEFR code wins); "native" only right next to it
LEVEL_WORDS = [("NATIVE", r"native|mother tongue|rodil\w*"),
               ("B2", r"fluen\w*|excellent|advanced|proficien\w*|strong|professional|perfect\w*|plynul\w*|výborn\w*|"
                      r"pokročil\w*|perfektn\w*|aktivn\w*"),
               ("B1", r"intermediate|good|working|communicat\w*|technical|dobr\w*|komunikativn\w*|technick\w*|"
                      r"pracovn\w*"),
               ("A2", r"basic|elementary|základn\w*")]
LEVEL_NEAR, NATIVE_NEAR = 40, 12  # characters
CITIZENSHIP_WORDS = re.compile(r"občanstv\w*|státní(?:ho|m)? občan\w*|státní příslušnost\w*|citizen\w*",
                               re.IGNORECASE)
NOT_A_REQUIREMENT = re.compile(r"regardless|without regard|bez ohledu|discriminat\w*|diskrimin\w*|"
                               r"equal (?:employment )?opportunit\w*|national origin|protected", re.IGNORECASE)
WELCOMED = re.compile(r"výhod\w*|advantage\w*|a plus|nice[- ]to[- ]have|preferred|welcome\w*|vítan\w*|uvítáme|"
                      r"bonus\w*|není podmínkou|not required|not essential|optional", re.IGNORECASE)
# The conditions' own facts are no skills: a degree, studies, a spoken language
OTHER_FACTS = re.compile(r"degree|universit\w*|bachelor|master|education|student|graduate|\bfields?\b|background|"
                         + "|".join(LANGUAGE_WORDS.values()), re.IGNORECASE)
# What every developer does: no requirement to check in a CV (spec section 23)
GENERIC = re.compile(r"debug\w*|troubleshoot\w*|code reviews?|refactor\w*|bug[- ]?fix\w*|feature implementation|"
                     r"software development (?:life ?cycle|process)|sdlc|clean code|best practices|"
                     r"performance optimi[sz]\w*", re.IGNORECASE)
GENERIC_TECH = {"Debugging/performance"}
# CV lines that name no skill of the candidate's: what they are still learning, and schools
LEARNING = re.compile(r"\bin progress\b|not (?:yet )?(?:to be presented as )?done|currently learning|učím se",
                      re.IGNORECASE)
SCHOOL = re.compile(r"universit\w*|univerzit\w*|college|school|škol\w*|fakult\w*|faculty", re.IGNORECASE)
# Technologies close enough: the CV has one of a group, the ad asks for another → similar
SIMILAR = [{"Django", "Flask", "FastAPI"}, {"React", "Vue", "Angular", "Frontend (any)"},
           {"SQL", "PostgreSQL", "MySQL"}, {"MongoDB", "Redis", "NoSQL", "Elasticsearch"},
           {"AWS", "Azure", "GCP", "Cloud (any)"}, {"JavaScript", "TypeScript"}]
ALTERNATIVES = re.compile(r"\bor\b|\bany\b|one of|such as|e\.g\.|\bnebo\b|\bči\b", re.IGNORECASE)
# Words that say nothing about a skill outside the dictionary: the rest is looked for in the CV
FILLER = {"and", "with", "of", "in", "the", "a", "an", "for", "on", "to", "experience", "knowledge", "skills", "skill",
          "understanding", "familiarity", "familiar", "basic", "basics", "strong", "good", "solid", "proficiency",
          "proficient", "working", "hands-on", "practical", "advanced", "deep", "excellent", "ability", "using",
          "usage", "use", "concepts", "concept", "fundamentals", "principles", "tools", "tool", "etc", "e.g.",
          "including", "like", "such", "as", "or", "at", "least", "one", "is", "are", "be"}

# Czech puts endings on technology names ("v Pythonu", "s Gitem", "Linuxovým shellem"), and the dictionary looks
# for whole words: such forms are turned back into the name first
_PLAIN = sorted({alias for name, aliases in insights.REQUIREMENTS.items() if name not in settings.NOT_SKILLS
                 for alias in aliases if re.fullmatch(r"[a-z]{3,}", alias)}, key=len, reverse=True)
_CZECH_ENDINGS = re.compile(r"(?<![\w#+.])(" + "|".join(_PLAIN) + r")(?:u|em|a|y|ou|ech|ům|ách|ov\w*)(?![\w#+])",
                            re.IGNORECASE)
_CZECH_FORMS = [(re.compile(r"(?<![\w#+.])jav(?:ě|ou|u|y)(?![\w#+])", re.IGNORECASE), "Java"),
                (re.compile(r"(?<![\w#+.])céč(?:ko|ka|ku|kem)(?![\w#+])", re.IGNORECASE), "C++")]


def _base_forms(text: str) -> str:
    text = _CZECH_ENDINGS.sub(r"\1", text)
    for pattern, name in _CZECH_FORMS:
        text = pattern.sub(name, text)
    return text


def technologies(text: str) -> set[str]:
    """Dictionary technologies written in a text, also in Czech forms: "C#" is not "C", "go to market" is not Go;
    not experience, spoken languages or a degree."""
    return set(settings.detect_skills(_base_forms(text)))


def spans(text: str) -> list[tuple[int, int, str]]:
    """Where the dictionary's technologies are written in a text, also in Czech forms: (start, end, name) in
    order, without overlaps (for colouring the ad in the card)."""
    found = [(m.start(), m.end(), name) for name in insights.REQUIREMENTS if name not in settings.NOT_SKILLS
             for m in settings.skill_pattern(name).finditer(text)]
    for m in _CZECH_ENDINGS.finditer(text):
        found += [(m.start(), m.end(), name) for name in technologies(m.group(1))]
    for pattern, base in _CZECH_FORMS:
        found += [(m.start(), m.end(), name) for m in pattern.finditer(text) for name in technologies(base)]
    kept, end = [], 0
    for start, stop, name in sorted(found, key=lambda span: (span[0], -span[1])):
        if start >= end:
            kept.append((start, stop, name))
            end = stop
    return kept


def _cv_lines(cv_text: str, schools: bool = True) -> list[str]:
    """The CV's lines about what the candidate can do: not what they are still learning ("In progress: pytest", the
    author's CV says not to present it as done), and without schools if asked ("University of Finance" is no finance
    knowledge)."""
    return [line for line in cv_text.splitlines()
            if not LEARNING.search(line) and (schools or not SCHOOL.search(line))]


@functools.lru_cache(maxsize=4)
def cv_technologies(cv_text: str) -> frozenset[str]:
    """The candidate's technologies, from the CV (the same text for every job of a pass or a recount; frozen: the
    cache hands the same set to everyone)."""
    return frozenset(technologies("\n".join(_cv_lines(cv_text))))


def _ordered(names: set[str]) -> str:
    """Names in dictionary order (languages first), comma-separated."""
    return ", ".join(name for name in insights.REQUIREMENTS if name in names) or "none"


def facts(job: Job) -> str:
    """What the program found in the ad, for the model: the technologies written in it (spec section 23)."""
    named = technologies(f"{job.title}\n{job.description}")
    if not named:
        return ("Technologies a program found written in this ad: no known technologies. Do not add technologies "
                "it does not name.")
    return (f"Technologies a program found written in this ad (it doesn't know whether they are required): "
            f"{_ordered(named)}.")


def _with_families(names: set[str]) -> set[str]:
    return names.union(*(family for family in FAMILIES if family & names))


def _core(skill: str) -> str:
    """A skill without the model's note about the CV: "Django (has FastAPI)" is about Django."""
    return re.sub(r"\((?:has|you have|candidate has)\b[^)]*\)", " ", skill, flags=re.IGNORECASE)


def _clean(text) -> str:
    return re.sub(r"\*\*|__|`", "", str(text or "")).strip()  # the model sometimes writes Markdown


def _phrase_in_cv(text: str, cv_text: str) -> bool:
    """A skill outside the dictionary is the CV's if all its words (without "experience", "basic"…) are in one line
    of it; a word counts by its beginning ("reporting" is found in "reports")."""
    words = [word for word in re.findall(r"[^\W\d_][\w+#.-]*", text.lower()) if word not in FILLER]
    if not words:
        return False
    stems = [re.compile(r"\b" + re.escape(word[:max(4, len(word) - 3)]), re.IGNORECASE) for word in words]
    return any(all(stem.search(part) for stem in stems)
               for line in _cv_lines(cv_text, schools=False) for part in re.split(r"[.;]", line))


def match(skill: str, named: set[str], known: set[str], cv_text: str) -> str:
    """✓ / ≈ / ✕ of one requirement of the ad (spec section 23): "yes", "similar" or "no". Only the technologies
    the ad names count; of alternatives ("Python, Java or Go") one is enough; a part of them, or a technology of the
    same group (Django for FastAPI), is similar. Another programming language is never similar: C# is not C++."""
    core = _core(skill)
    found = (technologies(core) - GENERIC_TECH) & named
    if not found:
        return "yes" if _phrase_in_cv(core, cv_text) else "no"
    have = found & _with_families(known)
    if have and (have == found or ALTERNATIVES.search(core)):
        return "yes"
    if have or any(group & found and group & known for group in SIMILAR):
        return "similar"
    return "no"


def _skills(items, required: bool, named: set[str], known: set[str], cv_text: str) -> list[dict]:
    """The model's requirements, each matched with the CV by the program; dropped: technologies the ad doesn't
    name, years of experience, soft skills, a degree or a language (the conditions check them), debugging and
    code review (every developer's work)."""
    kept = []
    for item in items if isinstance(items, list) else []:
        text = _clean(item.get("skill") if isinstance(item, dict) else item)  # before 1.5.0: {"skill", "match"}
        if not text:
            continue
        found = technologies(_core(text))
        if found <= GENERIC_TECH and (found or GENERIC.search(text)):
            continue
        if YEARS.search(text) or (not found and (SOFT_SKILLS.search(text) or OTHER_FACTS.search(text))):
            continue  # a technology the dictionary can't find in a Czech ad stays: "statistika" is Statistics
        kept.append({"skill": text, "required": required, "match": match(text, named, known, cv_text)})
    return kept


def _condition(name: str, ok: bool, detail: str, reason: str = "") -> dict:
    return {"name": name, "ok": ok, "detail": detail, "reason": reason}


def _degree(extraction: dict, ad: str, s: Settings) -> dict:
    need = extraction.get("degree") if extraction.get("degree") in DEGREES else "none"
    while need != "none" and not re.search(DEGREE_WORDS[need], ad, re.IGNORECASE):
        need = DEGREES[DEGREES.index(need) - 1]  # not in the ad: at most the level it does name
    if need == "none":
        return _condition("Degree", True, "Not asked")
    name = DEGREE_NAMES[need]
    welcome = bool(extraction.get("students_welcome"))
    if EDUCATION_RANK.get(s.education, 0) >= DEGREES.index(need) or (
            welcome and need == "bachelor" and s.education == "studying"):
        return _condition("Degree", True, f"{name}, students welcome" if welcome else name)
    return _condition("Degree", False, f"{name} required · you: {EDUCATION.get(s.education, '').lower()}",
                      f"Requires a {name}")


def _experience(extraction: dict, ad: str, s: Settings) -> dict:
    try:
        need = max(0, min(int(extraction.get("min_years") or 0), 30))
    except (TypeError, ValueError):
        need = 0
    if need and not YEARS.search(ad):
        need = 0  # no years written in the ad: the model's guess
    if not need:
        return _condition("Experience", True, "Not asked")
    if need <= EXPERIENCE_YEARS.get(s.experience, 0) + 1:  # a year short is still worth a try
        return _condition("Experience", True, f"{need}+ years")
    return _condition("Experience", False, f"{need}+ years · you: {EXPERIENCE.get(s.experience, '').lower()}",
                      f"Requires {need}+ years of experience")


def _title_rank(title: str) -> int | None:
    plain = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title)
    ranks = [rank for pattern, rank in TITLE_LEVELS if re.search(rf"\b(?:{pattern})\b", plain, re.IGNORECASE)]
    return min(ranks) if ranks else None


def _level(extraction: dict, job: Job, s: Settings) -> dict:
    title = _title_rank(job.title)
    rank = title if title is not None else LEVEL_RANK.get(extraction.get("seniority"))  # the title is the ad's word
    if rank is None:
        return _condition("Level", True, "Not stated")
    levels = [level for level in LEVELS if level in s.levels] or ["junior"]
    label = LEVELS[rank].capitalize()
    if rank <= LEVEL_RANK[levels[-1]] + 1:  # one step up is worth a try
        return _condition("Level", True, label)
    return _condition("Level", False, f"{label} · you: {', '.join(levels)}", f"{label} role")


def _sentence(ad: str, start: int, end: int) -> str:
    """The sentence (or line) of the ad around text[start:end]."""
    left = max(ad.rfind(mark, 0, start) for mark in ".;!?\n") + 1
    rights = [i for i in (ad.find(mark, end) for mark in ".;!?\n") if i != -1]
    return ad[left:min(rights) if rights else len(ad)]


def _ad_level(name: str, ad: str) -> tuple[bool, str | None]:
    """Whether the ad requires the language (writes it, not only as "an advantage") and the level the words next to
    it mean: a CEFR code first, else the closest level word; None: no level word."""
    mentions = [m for m in re.finditer(rf"\b(?:{LANGUAGE_WORDS[name]})", ad, re.IGNORECASE)
                if not WELCOMED.search(_sentence(ad, m.start(), m.end()))]
    codes, words = [], []
    for m in mentions:
        start = max(0, m.start() - LEVEL_NEAR)
        window = ad[start:m.end() + LEVEL_NEAR]
        for found in re.finditer(r"\b(?:[ABC][12])\b|" + "|".join(rf"\b(?:{w})" for _, w in LEVEL_WORDS), window,
                                 re.IGNORECASE):
            at = start + found.start()
            distance = m.start() - (at + len(found.group(0))) if at < m.start() else at - m.end()
            code = found.group(0).upper()
            if code in RANKS:
                codes.append((distance, code))
                continue
            level = next(level for level, w in LEVEL_WORDS if re.fullmatch(w, found.group(0), re.IGNORECASE))
            if level != "NATIVE" or distance <= NATIVE_NEAR:  # "native English", not "with native speakers of…"
                words.append((distance, level))
    best = min(codes or words, default=None)
    return bool(mentions), best[1] if best else None


def _language(extraction: dict, ad: str, s: Settings) -> dict:
    """The model says which languages the ad needs (spec section 23); the program keeps those the ad writes as
    required and takes their level from the ad's words: the model puts "native" everywhere."""
    texts, missing = [], []
    for item in extraction.get("languages") or []:
        said = str(item.get("language") or "") if isinstance(item, dict) else ""
        options = [(name, level) for name in LANGUAGE_WORDS
                   if re.search(rf"\b(?:{LANGUAGE_WORDS[name]})", said, re.IGNORECASE)
                   for written, level in [_ad_level(name, ad)] if written]
        if not options:
            continue  # a language the ad doesn't write, or only as "an advantage": the model's guess
        text = " or ".join(f"{name} {level.replace('NATIVE', 'native')}" if level else name
                           for name, level in options)
        texts.append(text)
        haves = {name: next((have for known, have in s.languages.items()
                             if known.lower() in (name.lower(), TWINS.get(name, "").lower())), None)
                 for name, _ in options}
        if not any(haves[name] is not None and (level is None or RANKS.get(haves[name].upper(), 0) >= RANKS[level] - 1)
                   for name, level in options):  # one level short is worth a try
            have = ", ".join(f"{name} {haves[name]}" if len(options) > 1 else haves[name]
                             for name, _ in options if haves[name]) or "not listed"
            missing.append((text, have))
    if not texts:
        return _condition("Language", True, "Not asked")
    if not missing:
        return _condition("Language", True, ", ".join(texts))
    text, have = missing[0]
    return _condition("Language", False, f"{text} · you: {have}", f"Requires {text}")


def _citizenship(extraction: dict, ad: str) -> dict:
    """The citizenship the ad requires (spec section 25): the model names it, the ad must write it, and not only in
    "we don't discriminate by … citizenship". A warning, not a rule-out: the card says it, the score stays."""
    said = re.sub(r"\s*citizen\w*", "", _clean(extraction.get("citizenship")), flags=re.IGNORECASE).strip()
    written = any(not NOT_A_REQUIREMENT.search(_sentence(ad, m.start(), m.end()))
                  for m in CITIZENSHIP_WORDS.finditer(ad))
    if not said or said.lower() in ("none", "not stated", "no") or not written:
        return {**_condition("Citizenship", True, "Not asked"), "warn": False}
    label = ("Czech citizenship" if re.search(r"czech|česk|\bčr\b", said, re.IGNORECASE) else
             "EU citizenship" if re.search(r"\beu\b|europ", said, re.IGNORECASE) else f"{said} citizenship")
    return {**_condition("Citizenship", True, f"{label} required", f"Requires {label}"), "warn": True}


def _location(extraction: dict, s: Settings) -> dict:
    workplace = extraction.get("workplace")
    place = _clean(extraction.get("place"))
    own = any(re.search(re.escape(city), place, re.IGNORECASE) for city in {s.city, juniorguru_place(s.city)})
    fine = own or not place or re.search(FINE_PLACES, place, re.IGNORECASE)
    if workplace == "remote":
        if not s.remote:
            return _condition("Location", False, f"Remote · you want to work in {s.city}", "A remote-only job")
        if not fine:
            return _condition("Location", False, f"Remote, {place}", f"Remote only for {place}")
        return _condition("Location", True, f"Remote, {place}" if place else "Remote")
    if workplace in ("office", "hybrid"):
        # "Kladno, Czech Republic": the country says nothing, the city does
        city = re.sub(rf"(?:{FINE_PLACES})(?:\s+republi\w*)?", " ", place, flags=re.IGNORECASE).strip(" ,;-")
        if not (own or not city):
            return _condition("Location", False, f"{place}, {workplace}", f"An office in {place}")
        return _condition("Location", True, f"{place}, {workplace}" if place else workplace.capitalize())
    return _condition("Location", True, place or "Not stated")


def _area(extraction: dict, s: Settings) -> dict:
    """The job fits if one of its areas (one or two: a job between Embedded and Backend) is the candidate's."""
    areas = [area for area in extraction.get("areas") or [extraction.get("area")] if area] or ["Other IT"]
    if all(area == "Not IT" for area in areas):
        return _condition("Area", False, "Not an IT job", "Not an IT job")
    wanted = set(s.areas)
    if "Full-stack" in wanted:
        wanted |= {"Backend", "Frontend"}
    if wanted & {"Backend", "Frontend"}:
        wanted.add("Full-stack")
    shown = ", ".join(areas)
    if areas == ["Other IT"] or any(area in wanted for area in areas):  # "Other IT" next to an area is no wildcard
        return _condition("Area", True, shown)
    return _condition("Area", False, f"{shown} · not one of your areas", f"{areas[0]} isn't one of your areas")


def _foreign_languages(job: Job, named: set[str], mine: set[str]) -> set[str]:
    """The job's programming languages when the CV has none of them (and has some language): those of the title,
    else all the ad names. Read from the ad itself: the model may list the CV's skills instead of the ad's, or
    file "C#, Java or C++" under nice-to-haves."""
    if not mine:
        return set()
    languages = (technologies(job.title) & LANGUAGES) or (named & LANGUAGES)
    return set() if not languages or languages & mine else languages


def _title_skills(must: list[dict], nice: list[dict], job: Job, known: set[str]) -> list[dict]:
    """Technologies in the title are the core of the job: the ones the model left out become must-haves."""
    listed = set().union(*(technologies(_core(item["skill"])) for item in must + nice))
    missing = technologies(job.title) - listed
    return [{"skill": name, "required": True, "match": "yes" if name in known else "no"}
            for name in insights.REQUIREMENTS if name in missing]


def verdict(extraction: dict, job: Job, cv_text: str, s: Settings) -> dict:
    """The program's verdict on one job (spec sections 21.3, 23) from the model's facts, the ad, the CV and the
    profile."""
    ad = f"{job.title}\n{job.description}"
    named = technologies(ad)
    known = cv_technologies(cv_text)
    mine = _with_families(known & LANGUAGES)
    must = _skills(extraction.get("must_have"), True, named, known, cv_text)
    nice = _skills(extraction.get("nice_to_have"), False, named, known, cv_text)
    must += _title_skills(must, nice, job, known)
    conditions = [_degree(extraction, ad, s), _experience(extraction, ad, s), _level(extraction, job, s),
                  _language(extraction, ad, s), _citizenship(extraction, ad), _location(extraction, s),
                  _area(extraction, s)]
    failed = [c for c in conditions[:-1] if not c["ok"]]
    must_share = sum(MATCH[i["match"]] for i in must) / len(must) if must else 0.0
    nice_share = sum(MATCH[i["match"]] for i in nice) / len(nice) if nice else must_share
    share = round(MUST_PART * must_share + (1 - MUST_PART) * nice_share, 6)  # 0.75 stays 0.75 at a band's edge
    count = f"{sum(i['match'] != 'no' for i in must)} of {len(must)} must-haves"
    if nice:
        count += f" · {sum(i['match'] != 'no' for i in nice)} of {len(nice)} nice-to-haves"
    foreign = _foreign_languages(job, named, mine)
    if failed:
        name, score, reason = OUT, 2 if len(failed) == 1 else 1, failed[0]["reason"]
    elif not conditions[-1]["ok"]:
        name, score, reason = OTHER, 3, conditions[-1]["reason"]
    elif foreign:
        reason = (f"Main language {_ordered(foreign)} isn't in your CV" if len(foreign) == 1
                  else f"None of the job's languages is in your CV: {_ordered(foreign)}")
        name, score = STRETCH, 4
    elif not must:
        name, score, reason = WORTH, 6, "The ad names few concrete requirements: read it before applying"
    elif share >= 0.75 and must_share >= 0.7 and len(must) < FEW_MUST:
        requirements = "requirement" if len(must) == 1 else "requirements"
        name, score, reason = WORTH, 7, f"Only {len(must)} {requirements} named: read the ad before applying"
    elif share >= 0.75 and must_share >= 0.7:
        name, score = STRONG, 10 if share >= 0.95 else 9 if share >= 0.85 else 8
        reason = f"{count} · all conditions met"
    elif share >= 0.5:
        name, score, reason = WORTH, 7 if share >= 0.6 else 6, count
    else:
        name, score, reason = STRETCH, 5 if share >= 0.3 else 4, count
    warnings = [c["reason"] for c in conditions if c.get("warn")]
    if warnings and name not in (OUT, OTHER):  # the job stays, but the verdict line says what to check first
        reason = " · ".join([reason.removesuffix(" · all conditions met"), *(f"⚠ {w}" for w in warnings)])
    about = _clean(extraction.get("about"))
    return {
        "verdict": name, "score": score, "reason": reason, "conditions": conditions, "must": must, "nice": nice,
        "about": about, "extraction": extraction,
        # What the Insights tab and older parts of the app read
        "summary": about, "have": [i["skill"] for i in must + nice if i["match"] != "no"],
        "missing": [i["skill"] for i in must + nice if i["match"] == "no"],
        "risks": [c["reason"] for c in conditions if not c["ok"] or c.get("warn")],
    }

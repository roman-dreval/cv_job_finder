"""What the program says about a job (spec sections 28, 27 and 23). The model reads an ad without seeing the CV and
copies the ad's words for every fact; the program checks the quotes (job_finder.quotes) and builds the card: the
job's group by level, the user's tags it mentions, the ad's facts as marks. Nothing is judged or hidden here: a small
local model reads well and judges badly, and so did every score built on its reading."""
import functools
import re

from job_finder import insights, levels, llm, quotes, settings
from job_finder.settings import EXPERIENCE, LEVELS, Settings
from job_finder.sources import Job, juniorguru_place

FAMILIES = [{"JavaScript", "TypeScript"}]  # in the main-language check one counts for the other
LANGUAGES = set(settings.PROGRAMMING_LANGUAGES)

EDUCATION_RANK = {"none": 0, "studying": 0.5, "bachelor": 1, "master": 2, "phd": 3}
# The degrees a quote names; the lowest of them is the one it asks for ("Bachelor's or Master's")
DEGREE_WORDS = {
    "phd": r"ph\.?\s?d|doctor\w*|doktor\w*",
    "master": r"master\w*|\bmsc\b|m\.sc|\bms\b|\bm\.s\.|magist\w*|\bing\.|inženýr\w*|postgraduate|\bgraduate degree",
    "bachelor": r"bachelor\w*|\bbsc\b|b\.sc|\bbs\b|bakal\w*|\bbc\b|undergraduate",
}
DEGREE_RANK = {"phd": 3, "master": 2, "bachelor": 1}
DEGREE_NAMES = {"phd": "PhD", "master": "Master's", "bachelor": "Bachelor's"}
# A degree that the quote doesn't name: "university education" (counted as a bachelor's)
ANY_DEGREE = re.compile(r"degree|universit\w*|college|vysokoškol\w*|\bvš\b|vysok\w* škol\w*", re.IGNORECASE)
STUDYING = re.compile(r"\bstudying\b|\bstudents?\b|enrol\w*|studuj\w*|študuj\w*|študent\w*|student\w*",
                      re.IGNORECASE)  # an ad asking for students: studying is what it wants
# An ad that takes secondary school too asks for no degree: "SŠ nebo VŠ vzdělání", "maturita"
SECONDARY = re.compile(r"\bsš\b|středoškol\w*|střední\w* škol\w*|maturit\w*|high school|secondary", re.IGNORECASE)
LESS = re.compile(r"\b(?:méně|menej|less)\b", re.IGNORECASE)  # "méně seniorním kolegům": a level below is welcome
MARK_CHARS = 30  # a quote inside a mark of the list row is cut to this
EXPERIENCE_YEARS = {"none": 0, "under1": 0.5, "1-2": 2, "3-5": 5, "5plus": 10}
FAR_YEARS = 2.5  # years asked beyond the profile's that make a mark (3+ for "Under 1 year")
LEVEL_RANK = {level: rank for rank, level in enumerate(LEVELS)}  # intern 0 … lead 4
REMOTE_WORDS = re.compile(r"remote\w*|home ?office|z domova|na dálku|work from home|wfh", re.IGNORECASE)
# Remote now and then: the office must still be within reach ("occasional home office", "hybridný režim"); unless
# the remote work is whole ("100% remote, a hybrid schedule possible")
PARTLY_REMOTE = re.compile(r"\b(?:occasional\w*|partial\w*|partly|some)\s+(?:home ?office|remote\w*)|hybrid\w*|"
                           r"občasn\w*|příležitostn\w*|príležitostn\w*|částečn\w*|čiastočn\w*", re.IGNORECASE)
FULLY_REMOTE = re.compile(r"100\s*%\s*(?:remote|home ?office)|fully remote|full[- ]?remote|remote[- ](?:first|only)",
                          re.IGNORECASE)
UNPAID = re.compile(r"unpaid|neplacen\w*|bez nároku na mzdu|bez odměny", re.IGNORECASE)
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
CITIZENSHIP_WORDS = re.compile(r"občanstv\w*|státní(?:ho|m)? občan\w*|státní příslušnost\w*|citizen\w*",
                               re.IGNORECASE)
NOT_A_REQUIREMENT = re.compile(r"regardless|without regard|bez ohledu|discriminat\w*|diskrimin\w*|"
                               r"equal (?:employment )?opportunit\w*|national origin|protected", re.IGNORECASE)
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


_CZECH_LETTERS = re.compile(r"[ěščřžýáíéůúťďňľĺôä]", re.IGNORECASE)
LONG_TEXT = 400  # a text this long without one Czech or Slovak letter is not Czech: its words have no such endings


def _base_forms(text: str) -> str:
    if len(text) > LONG_TEXT and not _CZECH_LETTERS.search(text):
        return text  # looking for the endings is the slow part, and most ads are English
    text = _CZECH_ENDINGS.sub(r"\1", text)
    for pattern, name in _CZECH_FORMS:
        text = pattern.sub(name, text)
    return text


def technologies(text: str) -> set[str]:
    """Dictionary technologies written in a text, also in Czech forms: "C#" is not "C", "go to market" is not Go;
    not experience, spoken languages or a degree."""
    return set(settings.detect_skills(_base_forms(text)))


def tags(job: Job, skill_list: list[str]) -> list[str]:
    """The user's skills an ad mentions (spec section 28.2), in their order: a dictionary skill by its spellings and
    Czech forms ("k8s", "v Pythonu"), any other as a whole word. Only these skills are looked for: the whole
    dictionary over every ad is slow."""
    return _tags(_base_forms(f"{job.title}\n{job.description}"), skill_list)


def _tags(base: str, skill_list: list[str]) -> list[str]:
    """The skills written in a text whose Czech forms are already turned into names."""
    return [skill for skill in skill_list
            if (settings.skill_pattern(skill) if skill in insights.REQUIREMENTS
                else re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE)).search(base)]


def _languages_in(base: str) -> set[str]:
    """The programming languages written in such a text: not the whole dictionary, which is slow over every ad."""
    return {name for name in LANGUAGES if settings.skill_pattern(name).search(base)}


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
    """The model's requirements (with their quotes checked), each matched with the CV by the program; dropped: years
    of experience, soft skills, a degree or a language (the conditions check them), debugging and code review
    (every developer's work)."""
    kept = []
    for item in items if isinstance(items, list) else []:
        text = _clean(item.get("skill") if isinstance(item, dict) else item)
        if not text:
            continue
        found = technologies(_core(text))
        if found <= GENERIC_TECH and (found or GENERIC.search(text)):
            continue
        if YEARS.search(text) or (not found and (SOFT_SKILLS.search(text) or OTHER_FACTS.search(text))):
            continue  # a technology the dictionary can't find in a Czech ad stays: "statistika" is Statistics
        kept.append({"skill": text, "required": required, "match": match(text, named, known, cv_text),
                     "quote": _clean(item.get("quote")) if isinstance(item, dict) else ""})
    return kept


def _foreign_languages(job: Job, named: set[str], mine: set[str]) -> set[str]:
    """The job's programming languages when the CV has none of them (and has some language): those of the title,
    else all the ad names. Read from the ad itself: the model may list the CV's skills instead of the ad's, or
    file "C#, Java or C++" under nice-to-haves."""
    if not mine:
        return set()
    languages = _languages_in(_base_forms(job.title)) or (named & LANGUAGES)
    return set() if not languages or languages & mine else languages


def _title_skills(must: list[dict], nice: list[dict], job: Job, known: set[str]) -> list[dict]:
    """Technologies in the title are the core of the job: the ones the model left out become must-haves."""
    listed = set().union(*(technologies(_core(item["skill"])) for item in must + nice))
    missing = technologies(job.title) - listed
    return [{"skill": name, "required": True, "match": "yes" if name in known else "no"}
            for name in insights.REQUIREMENTS if name in missing]


def _items(value) -> list:
    return value if isinstance(value, list) else []


def _row(kind: str, text: str, quote: str, mark: str) -> dict:
    """One line of "what the ad asks" for the card: mark is ok, warn, doubt or info."""
    return {"kind": kind, "text": text, "quote": quote, "mark": mark}


def _quoted(items, text: str) -> list[dict]:
    """The model's items whose quote is the ad's own words: one it made up counts for nothing (spec section 27.2)."""
    return [item for item in _items(items) if isinstance(item, dict) and quotes.found(_clean(item.get("quote")), text)]


def _profile_level(s: Settings, name: str) -> tuple[int, str]:
    """The profile's level of a language, Czech and Slovak counting for each other: its rank and how the profile
    writes it; (0, "") when the profile doesn't list it."""
    levels_ = [(quotes.RANKS.get(str(level).strip().upper(), 0), str(level).strip())
               for known, level in s.languages.items() if known.lower() in (name.lower(), TWINS.get(name, "").lower())]
    return max(levels_, default=(0, ""))


def _short(quote: str) -> str:
    """A quote cut to fit a mark in the list row."""
    return quote if len(quote) <= MARK_CHARS else quote[:MARK_CHARS - 1].rstrip() + "…"


def _wanted_levels(s: Settings) -> list[str]:
    return [level for level in LEVELS if level in s.levels] or ["junior"]


def _level_row(job: Job, group: str, s: Settings) -> dict:
    """The card's first line: the job's level and who names it (spec section 28.1). No mark for the list: the group
    says it already."""
    named = levels.describe(job)
    if group == levels.MINE:
        return _row("seniority", named, "", "ok")
    if named:
        return _row("seniority", f"{named} · you: {', '.join(_wanted_levels(s))}", "", "doubt")
    if group == levels.OTHER:
        return _row("seniority", f"Not named · {job.source} isn't a board for beginners", "", "info")
    return _row("seniority", "Not named", "", "info")


def _work(answer: dict, text: str, s: Settings, rows: list, marks: list) -> tuple[list[str], str]:
    """The kinds of work the model names and its one line about the job. Work outside IT or outside the user's areas
    is a mark; the main kind decides (the model writes it first): a penetration tester at a consultancy does IT
    work."""
    work = answer.get("work") if isinstance(answer.get("work"), dict) else {}
    types = [kind for kind in _items(work.get("types")) if kind in llm.TYPES] or ["Other IT"]
    wanted = set(s.areas) | {"Other IT"}
    if "Full-stack" in wanted:
        wanted |= {"Backend", "Frontend"}
    if wanted & {"Backend", "Frontend"}:
        wanted.add("Full-stack")
    quote = _clean(work.get("quote"))
    quote = quote if quotes.found(quote, text) else ""
    if types[0] in llm.NOT_IT:
        rows.append(_row("work", f"Not IT: {types[0]}", quote, "doubt"))
        marks.append(f"Not IT: {types[0]}")
    elif not any(kind in wanted for kind in types):
        rows.append(_row("work", f"Not your area: {types[0]}", quote, "warn"))
        marks.append(f"Not your area: {types[0]}")
    return types, _clean(work.get("about"))


def _languages(answer: dict, text: str, s: Settings, rows: list, marks: list) -> None:
    """Rows for the languages the ad requires in its own words; one the profile doesn't have, or two levels above
    its own, is a mark. The level comes from the quote's words, and whether it is required from its sentence: the
    model writes "native" where the ad says nothing, and marked "Výbornou znalost českého jazyka" as not required."""
    asked = set()
    for item in _quoted(answer.get("languages"), text):
        quote = _clean(item.get("quote"))
        said, written = quotes.language(str(item.get("language") or "")), quotes.language(quote)
        if not written or not quotes.required(quote, text):
            continue  # a language the quote doesn't name, or one the ad only welcomes
        name = said if said and re.search(quotes.LANGUAGE_STEMS[said], quote, re.IGNORECASE) else written
        asked.add(name)
        level = quotes.level(quote)
        need = quotes.RANKS[level] if level else 0
        have, label = _profile_level(s, name)
        shown = f"{name} {level.replace('NATIVE', 'native')}" if level else name
        you = f" · you: {label or 'none'}"
        if not have or need - have >= 2:
            rows.append(_row("language", shown + you, quote, "doubt"))
            marks.append(shown)
        else:
            rows.append(_row("language", shown + you if need > have else shown, quote,
                             "warn" if need > have else "ok"))
    if not asked & {"Czech", "Slovak"} and quotes.in_czech(text):
        # jobs.cz shows "Čeština (Výborná)" for most such ads, and that field doesn't reach us (spec section 27.2):
        # a line to look at in the card, too common to be a mark in the list
        have, label = _profile_level(s, "Czech")
        if have < quotes.RANKS["B2"]:
            rows.append(_row("language", f"Czech, level not stated · you: {label or 'none'}", "", "warn"))
        else:
            rows.append(_row("language", "Czech, level not stated", "", "ok"))


def _degree(quote: str) -> tuple[float, str]:
    """The degree an education quote asks for: its rank and its name for a mark; (0, "") when it names none."""
    named = [name for name, words in DEGREE_WORDS.items() if re.search(words, quote, re.IGNORECASE)]
    if named:
        lowest = min(named, key=DEGREE_RANK.get)  # "Bachelor's or Master's": a bachelor's is enough
        return DEGREE_RANK[lowest], DEGREE_NAMES[lowest]
    return (DEGREE_RANK["bachelor"], "Degree") if ANY_DEGREE.search(quote) else (0, "")


def _citizenship_label(quote: str) -> str:
    if re.search(r"czech|česk|\bčr\b", quote, re.IGNORECASE):
        return "Czech citizenship"
    return "EU citizenship" if re.search(r"\beu\b|europ", quote, re.IGNORECASE) else "Citizenship"


def _conditions(answer: dict, job: Job, text: str, s: Settings, rows: list, marks: list) -> None:
    """Rows for the other conditions, each with the ad's words. The strong ones are marks for the list (spec section
    28.3): years far beyond the profile's, a level above it named in the text, a degree above it, a workplace out
    of reach, no pay, a citizenship. The rest are lines of the card."""
    wanted = _wanted_levels(s)
    top = LEVEL_RANK[wanted[-1]]
    for item in _quoted(answer.get("conditions"), text):
        kind, quote = item.get("kind"), _clean(item.get("quote"))
        if kind not in llm.KINDS:
            continue
        detail, mark = "", "info"
        if kind == "experience":
            years, mark = quotes.years(quote), "warn"
            if years is not None:
                detail = f"Requires {years}+ years · you: {EXPERIENCE.get(s.experience, 'none').lower()}"
                if years >= EXPERIENCE_YEARS.get(s.experience, 0) + FAR_YEARS:
                    mark = "doubt"
                    marks.append(f"{years}+ years")
        elif kind == "seniority":
            said = set() if LESS.search(quote) else levels.named(quote)
            ranks = sorted(LEVEL_RANK[level] for level in said)
            if ranks and not said & set(wanted) and ranks[0] > top:
                name = LEVELS[ranks[0]].capitalize()
                detail = f"{name} level · you: {', '.join(wanted)}"
                mark = "doubt" if ranks[0] - top >= 2 else "warn"
                if not levels.named(job.title):  # the title's own level is the job's group already
                    marks.append(f"{name} level in the ad")
        elif kind == "education":
            need, name = _degree(quote)
            if STUDYING.search(quote):
                need = min(need, EDUCATION_RANK["studying"])  # "Studying for a degree in CS": a student fits
            if SECONDARY.search(quote) or not quotes.required(quote, text):
                need = 0  # "SŠ nebo VŠ": secondary school is enough; "a degree is a plus": not asked for
            if need > EDUCATION_RANK.get(s.education, 0):
                mark = "warn"
                marks.append(name)
        elif kind == "workplace":
            home = [place for place in (s.city, juniorguru_place(s.city)) if place]
            here = any(place.lower() in job.city.lower() for place in home)  # the site itself places the job there
            near = here or any(re.search(re.escape(place[:max(4, len(place) - 1)]), quote, re.IGNORECASE)
                               for place in home)  # "Prah": also Prahy, Prahu
            remote = REMOTE_WORDS.search(quote) and (FULLY_REMOTE.search(quote) or not PARTLY_REMOTE.search(quote))
            if not near and not (s.remote and remote):
                mark = "warn"
                marks.append(f"Place: {_short(quote)}")
        elif kind == "pay":
            if UNPAID.search(quote):
                mark = "warn"
                marks.append("Unpaid")
        elif kind == "citizenship":
            # Not a work permit, and not "we don't discriminate by … citizenship" (spec section 25)
            if CITIZENSHIP_WORDS.search(quote) and not NOT_A_REQUIREMENT.search(quotes.sentence(quote, text)):
                mark = "warn"
                marks.append(_citizenship_label(quote))
        rows.append(_row(kind, detail, quote, mark))


def verdict(answer: dict | None, job: Job, cv_text: str, s: Settings) -> dict:
    """What the program says about one job (spec section 28): its group by level, the user's tags it mentions and,
    once the model has read the ad (answer), the ad's facts as marks with its own words. Nothing here hides a job
    or moves it: the group and the number of tags alone give its place in the list."""
    read = isinstance(answer, dict)
    facts = answer if read else {}
    group = levels.group(job, s)
    base = _base_forms(f"{job.title}\n{job.description}")
    found = set(_tags(base, s.skills))
    rows, marks = [_level_row(job, group, s)], []
    must, nice, types, about, quoted_tags = [], [], [], "", {}
    if read:
        text = llm.ad_text(job)  # the text the model read: its quotes must be in it
        named = set(settings.detect_skills(base))
        known = cv_technologies(cv_text)
        types, about = _work(facts, text, s, rows, marks)
        _languages(facts, text, s, rows, marks)
        _conditions(facts, job, text, s, rows, marks)
        must = _skills(_quoted(facts.get("must_have"), text), True, named, known, cv_text)
        nice = _skills(_quoted(facts.get("nice_to_have"), text), False, named, known, cv_text)
        for item in must + nice:  # a skill the model names in its own words: "version control" for the ad's Czech
            for name in technologies(_core(item["skill"])) & (set(s.skills) - found):
                quoted_tags.setdefault(name, item["quote"])
        must += _title_skills(must, nice, job, known)
    else:
        named = _languages_in(base)
    foreign = _foreign_languages(job, named, _with_families((set(s.skills) | cv_technologies(cv_text)) & LANGUAGES))
    if foreign:
        rows.append(_row("stack", f"Main language {_ordered(foreign)} isn't among your skills" if len(foreign) == 1
                         else f"None of the job's languages is among your skills: {_ordered(foreign)}", "", "warn"))
        marks.append(f"Stack: {_ordered(foreign)}")
    marks = list(dict.fromkeys(marks))  # the model may name a language twice: one mark
    listed = [skill for skill in s.skills if skill in found or skill in quoted_tags]
    return {
        "verdict": levels.NAMES[group], "group": group, "rank": levels.RANK[group], "score": len(listed),
        "tags": listed, "tag_quotes": quoted_tags, "marks": marks, "read": read,
        "reason": " · ".join(listed) if listed else "None of your skills is named in the ad",
        "asks": rows, "must": must, "nice": nice, "types": types, "about": about,
        "extraction": answer if read else None,
        # What the Insights tab and older parts of the app read
        "summary": about, "have": [i["skill"] for i in must + nice if i["match"] != "no"],
        "missing": [i["skill"] for i in must + nice if i["match"] == "no"], "risks": list(marks),
    }

"""Verdicts (spec section 27, with 23 for the skills). The model reads an ad without seeing the CV and copies the
ad's words for every fact; the program checks the quotes (job_finder.quotes), matches the requirements with the CV
and gives the author's own three answers: Apply, Maybe or Not for you. The model doesn't judge: a small local model
reads well and judges badly."""
import functools
import re

from job_finder import insights, llm, quotes, settings
from job_finder.settings import EXPERIENCE, LEVELS, Settings
from job_finder.sources import Job, juniorguru_place

FAMILIES = [{"JavaScript", "TypeScript"}]  # in the main-language check one counts for the other
LANGUAGES = set(settings.PROGRAMMING_LANGUAGES)

APPLY, MAYBE, NOT_FOR_YOU = "Apply", "Maybe", "Not for you"  # the author's own three answers (spec section 27.3)
MATCH = {"yes": 1.0, "similar": 0.7, "no": 0.0}  # the share of a skill the candidate gets
MUST_PART = 0.8  # the must-haves' part of the share; nice-to-haves give the rest, a bonus that never sinks a job
FEW_MUST = 3  # fewer must-haves than this: too little for the top of the scale (spec section 23)
EDUCATION_RANK = {"none": 0, "studying": 0.5, "bachelor": 1, "master": 2, "phd": 3}
# The degree a quote names, the highest first
DEGREE_WORDS = {
    "phd": r"ph\.?\s?d|doctor\w*|doktor\w*",
    "master": r"master\w*|\bmsc\b|m\.sc|\bms\b|\bm\.s\.|magist\w*|\bing\.|inženýr\w*|postgraduate|graduate degree",
    "bachelor": r"bachelor\w*|\bbsc\b|b\.sc|\bbs\b|bakal\w*|degree|universit\w*|college|vysokoškol\w*|\bvš\b|"
                r"vysok\w* škol\w*",
}
DEGREE_RANK = {"phd": 3, "master": 2, "bachelor": 1}
STUDYING = re.compile(r"\bstudying\b|\bstudents?\b|currently enrolled|studuješ|studující|študent\w*|student\w*",
                      re.IGNORECASE)  # an ad asking for students: studying is what it wants
EXPERIENCE_YEARS = {"none": 0, "under1": 0.5, "1-2": 2, "3-5": 5, "5plus": 10}
FAR_YEARS = 2.5  # years asked beyond the profile's that make a job a Maybe (3+ for "Under 1 year")
LEVEL_RANK = {level: rank for rank, level in enumerate(LEVELS)}  # intern 0 … lead 4
# The level a title names, outside its parentheses ("Junior Developer (Mid/Senior welcome)" is junior)
TITLE_LEVELS = [(r"intern\w*|trainee|praktikant\w*|stáž\w*|student\w*", 0), (r"junior|jr", 1),
                (r"medior|mid-level|mid|regular", 2), (r"senior|sr", 3),
                (r"lead|principal|staff|head of|director|architect|vice president|vp|chief", 4)]
REMOTE_WORDS = re.compile(r"remote\w*|home ?office|z domova|na dálku|work from home|wfh", re.IGNORECASE)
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


def _base_forms(text: str) -> str:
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
    text = _base_forms(f"{job.title}\n{job.description}")
    return [skill for skill in skill_list
            if (settings.skill_pattern(skill) if skill in insights.REQUIREMENTS
                else re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE)).search(text)]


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


def _title_rank(title: str) -> int | None:
    plain = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title)
    ranks = [rank for pattern, rank in TITLE_LEVELS if re.search(rf"\b(?:{pattern})\b", plain, re.IGNORECASE)]
    return min(ranks) if ranks else None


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
    levels = [(quotes.RANKS.get(str(level).strip().upper(), 0), str(level).strip())
              for known, level in s.languages.items() if known.lower() in (name.lower(), TWINS.get(name, "").lower())]
    return max(levels, default=(0, ""))


def _languages(answer: dict, text: str, s: Settings, rows: list, doubts: list) -> set[str]:
    """Rows for the languages the ad requires in its own words; one the profile doesn't have, or two levels above
    its own, is a doubt. The level comes from the quote's words, and whether it is required from its sentence: the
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
            doubts.append(f"Requires {shown}{you} — «{quote}»")
        else:
            rows.append(_row("language", shown + you if need > have else shown, quote,
                             "warn" if need > have else "ok"))
    if not asked & {"Czech", "Slovak"} and quotes.in_czech(text):
        # jobs.cz shows "Čeština (Výborná)" for most such ads, and that field doesn't reach us (spec section 27.2)
        have, label = _profile_level(s, "Czech")
        you = f" · you: {label or 'none'}"
        if have < quotes.RANKS["B2"]:
            rows.append(_row("language", "Czech, level not stated" + you, "", "doubt"))
            doubts.append("The ad is in Czech and names no level: such ads usually ask for excellent Czech" + you)
        else:
            rows.append(_row("language", "Czech, level not stated", "", "ok"))
    return asked


def _conditions(answer: dict, text: str, s: Settings, rows: list, doubts: list) -> tuple[list[int], list[str]]:
    """Rows for the other conditions, each with the ad's words; years far beyond the profile's are a doubt, the rest
    are warnings to check or plain facts. Returns the levels the conditions name and the citizenships required."""
    seniority, citizenship = [], []
    levels = [level for level in LEVELS if level in s.levels] or ["junior"]
    top = LEVEL_RANK[levels[-1]]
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
                    doubts.append(f"{detail} — «{quote}»")
        elif kind == "seniority":
            rank = _title_rank(quote)
            if rank is not None:
                seniority.append(rank)
                if rank > top:
                    detail = f"{LEVELS[rank].capitalize()} role · you: {', '.join(levels)}"
                    mark = "doubt" if rank - top >= 2 else "warn"
        elif kind == "education":
            need = next((DEGREE_RANK[degree] for degree, words in DEGREE_WORDS.items()
                         if re.search(words, quote, re.IGNORECASE)), 0)
            if STUDYING.search(quote):
                need = min(need, EDUCATION_RANK["studying"])  # "Studying for a degree in CS": a student fits
            mark = "warn" if need > EDUCATION_RANK.get(s.education, 0) else "info"
        elif kind == "workplace":
            places = {place for place in (s.city, juniorguru_place(s.city)) if place}
            near = any(re.search(re.escape(place), quote, re.IGNORECASE) for place in places)
            mark = "info" if near or (s.remote and REMOTE_WORDS.search(quote)) else "warn"
        elif kind == "pay":
            mark = "warn" if UNPAID.search(quote) else "info"
        elif kind == "citizenship":
            # Not a work permit, and not "we don't discriminate by … citizenship" (spec section 25)
            if CITIZENSHIP_WORDS.search(quote) and not NOT_A_REQUIREMENT.search(quotes.sentence(quote, text)):
                mark = "warn"
                citizenship.append(quote)
        rows.append(_row(kind, detail, quote, mark))
    return seniority, citizenship


def _citizenship_label(quote: str) -> str:
    if re.search(r"czech|česk|\bčr\b", quote, re.IGNORECASE):
        return "Czech citizenship"
    return "EU citizenship" if re.search(r"\beu\b|europ", quote, re.IGNORECASE) else "citizenship"


def verdict(answer: dict, job: Job, cv_text: str, s: Settings) -> dict:
    """The program's verdict on one job (spec section 27.3) from the model's answer, the ad, the CV and the profile:
    Not for you (not the candidate's kind of work), Maybe (a doubt: a language, years or a level far above theirs,
    or none of the job's programming languages), else Apply. Other conditions are warnings with the ad's words."""
    extraction = answer
    answer = answer if isinstance(answer, dict) else {}
    text = llm.ad_text(job)  # the text the model read: its quotes must be in it
    named = technologies(f"{job.title}\n{job.description}")
    known = cv_technologies(cv_text)
    work = answer.get("work") if isinstance(answer.get("work"), dict) else {}
    about = _clean(work.get("about"))
    types = [kind for kind in _items(work.get("types")) if kind in llm.TYPES] or ["Other IT"]
    wanted = set(s.areas) | {"Other IT"}
    if "Full-stack" in wanted:
        wanted |= {"Backend", "Frontend"}
    if wanted & {"Backend", "Frontend"}:
        wanted.add("Full-stack")
    # The main kind of work decides (the model writes it first): a penetration tester at a consultancy does IT work
    other = types[0] if types[0] in llm.NOT_IT or not any(kind in wanted for kind in types) else None

    must = _skills(_quoted(answer.get("must_have"), text), True, named, known, cv_text)
    nice = _skills(_quoted(answer.get("nice_to_have"), text), False, named, known, cv_text)
    must += _title_skills(must, nice, job, known)
    must_share = sum(MATCH[i["match"]] for i in must) / len(must) if must else 0.0
    nice_share = sum(MATCH[i["match"]] for i in nice) / len(nice) if nice else must_share
    share = round(MUST_PART * must_share + (1 - MUST_PART) * nice_share, 6)  # 0.5 stays 0.5 at a band's edge
    count = f"{sum(i['match'] != 'no' for i in must)} of {len(must)} must-haves"
    if nice:
        count += f" · {sum(i['match'] != 'no' for i in nice)} of {len(nice)} nice-to-haves"

    rows, doubts = [], []
    _languages(answer, text, s, rows, doubts)
    seniority, citizenship = _conditions(answer, text, s, rows, doubts)
    levels = [level for level in LEVELS if level in s.levels] or ["junior"]
    top = LEVEL_RANK[levels[-1]]
    title_rank = _title_rank(job.title)  # the title is the ad's own word, a seniority condition the next best
    rank = title_rank if title_rank is not None else (seniority[0] if seniority else None)
    if rank is not None and rank > top:
        label = f"{LEVELS[rank].capitalize()} role · you: {', '.join(levels)}"
        if title_rank is not None:
            rows.append(_row("seniority", label, "", "doubt" if rank - top >= 2 else "warn"))
        if rank - top >= 2:
            doubts.append(label)
    foreign = _foreign_languages(job, named, _with_families(known & LANGUAGES))
    if foreign:
        doubts.append(f"Main language {_ordered(foreign)} isn't in your CV" if len(foreign) == 1
                      else f"None of the job's languages is in your CV: {_ordered(foreign)}")

    if other:
        name, score = NOT_FOR_YOU, 2
        reason = f"Not your kind of work: {other}" + (f" — {about}" if about else "")
    elif doubts:
        name, score, reason = MAYBE, 6 if share >= 0.5 else 5, doubts[0]
    else:
        name = APPLY
        score = min(7 + int(3 * share + 0.5), 10 if len(must) >= FEW_MUST else 8)
        reason = count if must else "The ad names no concrete requirements: read it before applying"
    if citizenship and name != NOT_FOR_YOU:  # the verdict line says what to check first (spec section 25)
        reason += f" · ⚠ Requires {_citizenship_label(citizenship[0])}"
    return {
        "verdict": name, "score": score, "reason": reason, "asks": rows, "must": must, "nice": nice,
        "types": types, "about": about, "extraction": extraction,
        # What the Insights tab and older parts of the app read
        "summary": about, "have": [i["skill"] for i in must + nice if i["match"] != "no"],
        "missing": [i["skill"] for i in must + nice if i["match"] == "no"],
        "risks": doubts + [f"{row['kind'].capitalize()}: «{row['quote']}»" for row in rows
                           if row["mark"] == "warn" and row["quote"]],
    }

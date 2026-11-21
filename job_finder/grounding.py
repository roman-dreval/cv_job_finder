"""What the program knows about a job (spec section 29): the user's skills its ad names, found by the dictionary also
in Czech forms ("v Pythonu"), its level, and whether it is in the list: it names the main skill and the user's level.
No AI: a short list the user reads himself needs none, and every score built on a model's reading went wrong."""
import functools
import re

from job_finder import insights, levels, settings
from job_finder.settings import Settings
from job_finder.sources import Job

# CV lines that name no skill of the candidate's: what they are still learning ("In progress: pytest")
LEARNING = re.compile(r"\bin progress\b|not (?:yet )?(?:to be presented as )?done|currently learning|učím se",
                      re.IGNORECASE)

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
    """The user's skills an ad mentions, in their order: a dictionary skill by its spellings and Czech forms ("k8s",
    "v Pythonu"), any other as a whole word. Only these skills are looked for: the whole dictionary over every ad is
    slow."""
    return _tags(_base_forms(f"{job.title}\n{job.description}"), skill_list)


def _tags(base: str, skill_list: list[str]) -> list[str]:
    """The skills written in a text whose Czech forms are already turned into names."""
    return [skill for skill in skill_list
            if (settings.skill_pattern(skill) if skill in insights.REQUIREMENTS
                else re.compile(rf"(?<!\w){re.escape(skill)}(?!\w)", re.IGNORECASE)).search(base)]


def card(job: Job, s: Settings) -> dict:
    """A job as the list sees it (spec sections 29, 30). score: how many of the user's skills its ad names when it is
    in the list, 0 when it isn't (it doesn't name the main skill, or not the user's level); badge: the list's level
    mark."""
    base = _base_forms(f"{job.title}\n{job.description}")
    found = _tags(base, s.skills)
    listed = bool(_tags(base, [s.main_skill])) and levels.fits(job, s)
    return {"score": len(found) if listed else 0, "tags": found, "level": levels.describe(job),
            "badge": levels.badge(job, s)}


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


@functools.lru_cache(maxsize=4)
def cv_technologies(cv_text: str) -> frozenset[str]:
    """The candidate's technologies, from the CV, without what they are still learning (the author's CV says not to
    present "In progress" as done); frozen: the cache hands the same set to everyone."""
    return frozenset(technologies("\n".join(line for line in cv_text.splitlines() if not LEARNING.search(line))))

"""The level of a job and the group it falls into for the user (spec section 28.1): the level words of its title,
else the level its site names. No judging: a job of another level is only kept apart, not thrown away."""
import re

from job_finder import config
from job_finder.settings import LEVELS, Settings
from job_finder.sources import Job

MINE, UNKNOWN, OTHER = "mine", "unknown", "other"
RANK = {MINE: 2, UNKNOWN: 1, OTHER: 0}  # the order of the groups in the list: the higher, the nearer the top
NAMES = {MINE: "Your level", UNKNOWN: "Level not named", OTHER: "Another level"}
BEGINNER = {"intern", "junior"}
# How a title names a level, also in Czech, Slovak and German. "intern" is not "internal" or "interné"
WORDS = {
    "intern": r"intern(?:ship\w*|s)?|trainee\w*|apprentice\w*|stáž\w*|praktik\w*|werkstudent\w*|"
              r"working student\w*|student\w*|študent\w*|absolvent\w*|graduates?|brigád\w*",
    "junior": r"junior\w*|jr|entry[- ]level|new grad\w*|začátečn\w*|absolvent\w*|graduates?",
    "mid": r"medior\w*|mid[- ]level|mid|regular|intermediate",
    "senior": r"seniors?|seniorn\w*|sr|experts?",  # not "any seniority", not "localization expertise"
    "lead": r"lead|principal|staff|head of|director|architects?|architekt\w*|vice president|vp|chief|vedoucí",
}
_PATTERNS = {level: re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.IGNORECASE) for level, words in WORDS.items()}
# How a site names the level of its job (Himalayas)
SITE = {"entry-level": {"intern", "junior"}, "mid-level": {"mid"}, "senior": {"senior"}, "manager": {"lead"},
        "director": {"lead"}, "executive": {"lead"}}


def named(text: str) -> set[str]:
    """The levels a title names; several when it names several ("Junior / Medior")."""
    return {level for level, pattern in _PATTERNS.items() if pattern.search(text)}


def of_site(text: str) -> set[str]:
    """The levels a site's own level field stands for ("Entry-level, Mid-level"); what it doesn't know, it skips."""
    return set().union(*(SITE.get(part.strip().lower(), set()) for part in text.split(",")))


def group(job: Job, s: Settings) -> str:
    """The job's group for the user's levels: MINE, UNKNOWN or OTHER. The title is the employer's own word, the
    site's level the next best."""
    wanted = set(s.levels) or {"junior"}
    found = named(job.title) or of_site(job.level)
    if found & wanted:
        return MINE
    if found:
        return OTHER
    if wanted <= BEGINNER and job.source not in config.JUNIOR_BOARDS:
        return OTHER  # a general board: an ad that doesn't say "junior" there is written for experienced people
    return UNKNOWN


def describe(job: Job) -> str:
    """Which level the job has and who says so, for the card; "" when nobody names one."""
    found = named(job.title)
    if found:
        return ", ".join(level for level in LEVELS if level in found).capitalize() + ": named in the title"
    if of_site(job.level):
        return f"{job.level}: {job.source} says so"
    return ""

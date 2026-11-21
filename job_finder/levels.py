"""The level of a job and the group it falls into for the user (spec section 28.1): the level words of its title,
else the level its site names, else what its text says about beginners. No judging: a job of another level is only
kept apart, not thrown away."""
import re

from job_finder import config
from job_finder.settings import LEVELS, Settings
from job_finder.sources import Job

MINE, UNKNOWN, OTHER = "mine", "unknown", "other"
RANK = {MINE: 2, UNKNOWN: 1, OTHER: 0}  # the order of the groups in the list: the higher, the nearer the top
NAMES = {MINE: "Your level", UNKNOWN: "Level not named", OTHER: "Another level"}
BEGINNER = {"intern", "junior"}
# How a title names a level, in English, Czech, Slovak, German and Polish. Not "internal" or "interní" (an in-house
# job), not "Mid Market" (a client's size), not a requisition number "JR-226156", not "Associate Manager"
ROLE = r"(?:engineer|developer|programmer|analyst|consultant|scientist|tester|specialist)\w*"
WORDS = {
    "intern": r"intern(?:ship\w*|s)?|trainee\w*|apprentic\w*|werkstudent\w*|working student\w*|student\w*|"
              r"študent\w*|stáž\w*|staż\w*|praktikant\w*|praktikum|praktyk\w*|brigád\w*|absolvent\w*|graduates?|"
              r"azubi|ausbildung|duales studium|placement|co-op|summer student\w*",
    "junior": r"junior\w*|jr\.?(?![-–]?\d)|entry[- ]?level|new grads?|graduates?|absolvent\w*|early[- ]career|"
              r"beginner\w*|začínající\w*|začátečn\w*|začínajúc\w*|začiatočn\w*|fresher\w*|(?:berufs)?einsteiger\w*|"
              rf"młodsz\w*|associate (?:software |data |qa |it )?{ROLE}|(?:product|data|software|technical) associate",
    "mid": r"medior\w*|mid(?:[- ]?level|[- ]weight)?(?![- ]?market)|middle|regular|intermediate|experienced|"
           r"zkušen\w*|skúsen\w*",
    "senior": r"seniors?|seniorn\w*|sr\.?|experts?|starsz\w*",  # not "any seniority", not "localization expertise"
    "lead": r"lead|leader|principal|staff|head of|director|architects?|architekt\w*|vice president|vp|chief|vedoucí|"
            r"lídr\w*|(?:team)?leiter\w*|kierownik\w*",
}
_PATTERNS = {level: re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.IGNORECASE) for level, words in WORDS.items()}
# A ladder by number: "Software Engineer II", "L1 Support", "Level 3"; a Roman numeral only after a word and before
# the end or a dash or bracket ("I/O Engineer" is none)
NUMBERED = {"I": "junior", "II": "mid", "III": "senior", "IV": "lead", "V": "lead",
            "1": "junior", "2": "mid", "3": "senior", "4": "lead", "5": "lead"}
_ROMAN = re.compile(r"(?<=\S\s)(I{1,3}|IV|V)(?=\s*(?:$|[-–(|,]))")
_TIER = re.compile(r"(?<!\w)(?:L|level\s*)([1-5])(?!\w)", re.IGNORECASE)
# How an ad's text says a beginner is welcome, when the title and the site name no level
WELCOME = re.compile(
    r"vhodn\w* (?:i |také |aj )?(?:pro|pre) (?:absolvent\w*|student\w*|študent\w*|začínající\w*|začínajúc\w*|"
    r"junior\w*)|(?:pro|pre) absolvent\w*|absolventsk\w* (?:program\w*|pozic\w*)|bez (?:nutnosti )?praxe|"
    r"praxe (?:není|nie je) (?:nutná|nutnou|podmínkou|podmienkou)|nevyžadujeme (?:praxi|zkušenost\w*)|"
    r"na začátku (?:své |tvé |vaší )?(?:profesní |pracovní )?kariéry|na začiatku (?:svojej |tvojej )?kariéry|"
    r"entry[- ]level|(?:suitable|ideal|perfect|great|open) for (?:recent |fresh )?(?:graduates?|students?|juniors?|"
    r"beginners?)|(?:recent|fresh|new) grad(?:uate)?s?|graduate (?:program\w*|scheme)|early[- ]career|"
    r"no (?:prior |previous |professional |commercial )?experience (?:is )?(?:required|needed|necessary)|"
    r"(?:berufs)?einsteiger\w*|absolvent(?:en|innen)", re.IGNORECASE)
# How a site names the level of its job (Himalayas)
SITE = {"entry-level": {"intern", "junior"}, "mid-level": {"mid"}, "senior": {"senior"}, "manager": {"lead"},
        "director": {"lead"}, "executive": {"lead"}}


def named(text: str) -> set[str]:
    """The levels a title names; several when it names several ("Junior / Medior")."""
    found = {level for level, pattern in _PATTERNS.items() if pattern.search(text)}
    found |= {NUMBERED[m.group(1)] for m in _ROMAN.finditer(text)}
    return found | {NUMBERED[m.group(1)] for m in _TIER.finditer(text)}


def of_site(text: str) -> set[str]:
    """The levels a site's own level field stands for ("Entry-level, Mid-level"); what it doesn't know, it skips."""
    return set().union(*(SITE.get(part.strip().lower(), set()) for part in text.split(",")))


def welcome(text: str) -> str:
    """The words of an ad that welcome a beginner ("vhodná i pro absolventy"), "" when it has none."""
    found = WELCOME.search(text)
    return found.group(0) if found else ""


def _levels(job: Job) -> tuple[set[str], str]:
    """The levels of a job and who names them: its title, its site, or its text for a beginner."""
    if title := named(job.title):
        return title, "named in the title"
    if site := of_site(job.level):
        return site, f"{job.level}: {job.source} says so"
    if words := welcome(job.description):
        return set(BEGINNER), f"the ad says «{words}»"
    return set(), ""


def group(job: Job, s: Settings) -> str:
    """The job's group for the user's levels: MINE, UNKNOWN or OTHER. The title is the employer's own word, the
    site's level the next best, then the ad's words about beginners."""
    wanted = set(s.levels) or {"junior"}
    found, _ = _levels(job)
    if found & wanted:
        return MINE
    if found:
        return OTHER
    if wanted <= BEGINNER and job.source not in config.JUNIOR_BOARDS:
        return OTHER  # a general board: an ad that doesn't say "junior" there is written for experienced people
    return UNKNOWN


def describe(job: Job) -> str:
    """Which level the job has and who says so, for the card; "" when nobody names one."""
    found, source = _levels(job)
    if not found:
        return ""
    if source.endswith("says so"):
        return source
    return ", ".join(level for level in LEVELS if level in found).capitalize() + ": " + source

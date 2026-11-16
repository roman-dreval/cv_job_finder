import pytest

from job_finder import levels
from job_finder.settings import Settings
from job_finder.sources import Job

BEGINNER = Settings(levels=["intern", "junior"])


def job(title, source="junior.guru", level=""):
    return Job(url="u", source=source, title=title, company="c", city="Prague", published="", description="",
               level=level)


@pytest.mark.parametrize("title, expected", [
    ("Junior Python Developer", {"junior"}),
    ("Jr. QA Engineer", {"junior"}),
    ("Ubuntu Sales Engineer (Entry-Level)", {"junior"}),
    ("Software Development Intern: Network Infrastructure", {"intern"}),
    ("Internship – Forward Deployed Software Engineer", {"intern"}),
    ("Student Part-time SRE – Database Automation", {"intern"}),
    ("Werkstudent Data Analyst (m/w/d)", {"intern"}),
    ("Praktikant Softwareentwicklung", {"intern"}),
    ("Datový analytik – brigáda (DPČ)", {"intern"}),
    ("Stážista v IT oddělení", {"intern"}),
    ("FrontEnd Developer - Trainee", {"intern"}),
    ("Hledá se Absolvent Programátor", {"intern", "junior"}),
    ("Graduate Software Engineer", {"intern", "junior"}),
    ("Mid-Level Full Stack Engineer", {"mid"}),
    ("Software Engineer - (Mid Level)", {"mid"}),
    ("Mediorní tester", {"mid"}),
    ("Senior Backend Developer", {"senior"}),
    ("Sr. Data Engineer", {"senior"}),
    ("Seniorní vývojář", {"senior"}),
    ("Staff Engineer", {"lead"}),
    ("Principal Software Engineer", {"lead"}),
    ("Head of Engineering", {"lead"}),
    ("Lead Developer", {"lead"}),
    ("Software Engineer – Backend", set()),
])
def test_a_title_names_its_levels(title, expected):
    assert levels.named(title) == expected


@pytest.mark.parametrize("title", [
    "AI/ML Engineer, Internal Platforms",
    "International Sales Engineer",
    "AI Builder – full-stack vývoj interných nástrojov",
    "Datový analytik interního auditu",
    "Staffing Coordinator",
    "Vývojář pro firmu ABC s.r.o.",
    "Python engineer with AI and localization expertise",
    "Linux Software Engineer (any seniority)",
    "Engineer, Customer Solutions Architecture",
])
def test_words_that_only_look_like_a_level(title):
    assert levels.named(title) == set()


def test_a_level_in_parentheses_and_several_levels_count():
    assert levels.named("Tester/ka (Junior-Medior)") == {"junior", "mid"}
    assert levels.named("Softvérový/á inžinier/ka - junior/medior/senior") == {"junior", "mid", "senior"}


def test_the_site_names_levels_its_own_way():
    assert levels.of_site("Entry-level") == {"intern", "junior"}
    assert levels.of_site("Mid-level, Senior") == {"mid", "senior"}
    assert levels.of_site("Mid-level, Manager") == {"mid", "lead"}
    assert levels.of_site("") == set() and levels.of_site("Something new") == set()


def test_your_level_in_the_title_is_your_group():
    assert levels.group(job("Junior Python Developer"), BEGINNER) == levels.MINE
    assert levels.group(job("Junior / Medior Software Developer"), BEGINNER) == levels.MINE  # any of them is yours
    assert levels.group(job("Senior Python Developer"), BEGINNER) == levels.OTHER
    assert levels.group(job("Senior Python Developer"), Settings(levels=["senior"])) == levels.MINE
    assert levels.group(job("Junior Python Developer"), Settings(levels=["senior"])) == levels.OTHER


def test_a_title_without_a_level_on_a_board_for_beginners_stays_listed():
    assert levels.group(job("Software Engineer – Backend"), BEGINNER) == levels.UNKNOWN


def test_a_beginner_gets_only_named_levels_from_general_boards():
    plain = job("Software Engineer – Backend", source="We Work Remotely")
    assert levels.group(plain, BEGINNER) == levels.OTHER  # written for experienced people
    assert levels.group(plain, Settings(levels=["junior", "mid"])) == levels.UNKNOWN
    assert levels.group(job("Junior Developer", source="We Work Remotely"), BEGINNER) == levels.MINE


def test_the_sites_own_level_counts_when_the_title_names_none():
    assert levels.group(job("Backend Developer", "Himalayas", "Entry-level"), BEGINNER) == levels.MINE
    assert levels.group(job("Backend Developer", "Himalayas", "Entry-level, Mid-level"), BEGINNER) == levels.MINE
    assert levels.group(job("Backend Developer", "Himalayas", "Mid-level"), BEGINNER) == levels.OTHER
    assert levels.group(job("Backend Developer", "Himalayas", "Mid-level"), Settings(levels=["mid"])) == levels.MINE
    assert levels.group(job("Senior Backend Developer", "Himalayas", "Entry-level"), BEGINNER) == levels.OTHER


def test_no_levels_in_the_settings_count_as_junior():
    assert levels.group(job("Junior Developer"), Settings(levels=[])) == levels.MINE


def test_where_the_level_comes_from():
    assert levels.describe(job("Tester/ka (Junior-Medior)")) == "Junior, mid: named in the title"
    assert levels.describe(job("Backend Developer", "Himalayas", "Mid-level")) == "Mid-level: Himalayas says so"
    assert levels.describe(job("Backend Developer")) == ""

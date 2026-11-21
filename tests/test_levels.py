from dataclasses import replace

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


def test_your_level_in_the_title_fits():
    assert levels.fits(job("Junior Python Developer"), BEGINNER)
    assert levels.fits(job("Junior / Medior Software Developer"), BEGINNER)  # any of them is yours
    assert not levels.fits(job("Senior Python Developer"), BEGINNER)
    assert levels.fits(job("Senior Python Developer"), Settings(levels=["senior"]))
    assert not levels.fits(job("Junior Python Developer"), Settings(levels=["senior"]))


def test_a_job_that_names_no_level_is_nobodys():
    for source in ("junior.guru", "We Work Remotely"):
        assert not levels.fits(job("Software Engineer – Backend", source), BEGINNER)
        assert not levels.fits(job("Software Engineer – Backend", source), Settings(levels=["mid"]))


def test_the_sites_own_level_counts_when_the_title_names_none():
    assert levels.fits(job("Backend Developer", "Himalayas", "Entry-level"), BEGINNER)
    assert levels.fits(job("Backend Developer", "Himalayas", "Entry-level, Mid-level"), BEGINNER)
    assert not levels.fits(job("Backend Developer", "Himalayas", "Mid-level"), BEGINNER)
    assert levels.fits(job("Backend Developer", "Himalayas", "Mid-level"), Settings(levels=["mid"]))
    assert not levels.fits(job("Senior Backend Developer", "Himalayas", "Entry-level"), BEGINNER)


def test_no_levels_in_the_settings_count_as_junior():
    assert levels.fits(job("Junior Developer"), Settings(levels=[]))


def test_where_the_level_comes_from():
    assert levels.describe(job("Tester/ka (Junior-Medior)")) == "Junior, mid: named in the title"
    assert levels.describe(job("Backend Developer", "Himalayas", "Mid-level")) == "Mid-level: Himalayas says so"
    assert levels.describe(job("Backend Developer")) == ""


@pytest.mark.parametrize("title, expected", [
    # Ladders by number: I is the first step, II the second…
    ("Software Engineer I", {"junior"}),
    ("Software Engineer II - Full Stack (Remote Eligible)", {"mid"}),
    ("Software Engineer III (Cloud)", {"senior"}),
    ("Machine Learning Engineer - IV (Biometrics)", {"lead"}),
    ("L1 Technical Support Engineer (Spanish-Speaking)", {"junior"}),
    ("Technical Support Engineer L2", {"mid"}),
    ("Linux Developer L3 Support", {"senior"}),
    ("Support Engineer, Level 1", {"junior"}),
    # Other names of the same levels
    ("Associate Software Engineer", {"junior"}),
    ("Applied AI Product Associate, Technical", {"junior"}),
    ("Early Career Software Engineer", {"junior"}),
    ("Fresher Python Developer", {"junior"}),
    ("Začínající Datový Analytik", {"junior"}),
    ("Začínajúci programátor", {"junior"}),
    ("Młodszy programista Python", {"junior"}),
    ("Berufseinsteiger Softwareentwicklung (m/w/d)", {"junior"}),
    ("Praktikum Softwareentwicklung", {"intern"}),
    ("Industrial Placement – Software Engineering", {"intern"}),
    ("Co-op Student, Software Development", {"intern"}),
    ("Middle SEO Specialist", {"mid"}),
    ("Junior/Mid-weight GenAI Engineer", {"junior", "mid"}),
    ("Experienced Developer", {"mid"}),
    ("Zkušený programátor Python", {"mid"}),
    ("Starszy programista Python", {"senior"}),
    ("Team Leader Backend", {"lead"}),
    ("Teamleiter Softwareentwicklung", {"lead"}),
    ("Team lídr vývoje", {"lead"}),
])
def test_more_names_of_a_level(title, expected):
    assert levels.named(title) == expected


@pytest.mark.parametrize("title", [
    "Account Manager Mid Market",  # the size of the client, not a level
    "JR-226156 Azure AI Foundry Engineer",  # a requisition number
    "I/O Systems Engineer",
    "Associate Manager, Internal Audit",  # a manager, not a beginner
    "Coop Retail Data Analyst",  # a shop chain
    "Python vývojář - V Praze",
])
def test_more_words_that_only_look_like_a_level(title):
    assert levels.named(title) == set()


@pytest.mark.parametrize("text", [
    "Pozice je vhodná i pro absolventy.",
    "Hledáme kolegu na začátku kariéry.",
    "Praxe není podmínkou.",
    "Pozícia je vhodná aj pre študentov.",
    "No prior experience is required.",
    "This role is ideal for recent graduates.",
    "An entry-level position in our backend team.",
])
def test_an_ad_that_welcomes_beginners_is_for_them(text):
    plain = replace(job("Python Developer"), description=text)
    assert levels.fits(plain, BEGINNER) and levels.fits(replace(plain, source="We Work Remotely"), BEGINNER)
    assert not levels.fits(plain, Settings(levels=["mid"]))
    assert levels.describe(plain).startswith("Intern, junior: the ad says «")


def test_the_title_and_the_site_say_more_than_the_text():
    text = "This role is ideal for recent graduates."
    assert not levels.fits(replace(job("Senior Python Developer"), description=text), BEGINNER)
    assert not levels.fits(replace(job("Python Developer", "Himalayas", "Mid-level"), description=text), BEGINNER)
    assert not levels.fits(replace(job("Python Developer"), description="We build great things."), BEGINNER)


# The list's level mark (spec section 30)

def test_the_mark_is_the_users_level():
    assert levels.badge(job("Python Intern"), BEGINNER) == "Intern"
    assert levels.badge(job("Junior Python dev"), BEGINNER) == "Junior"
    assert levels.badge(job("Graduate Python Engineer"), BEGINNER) == "Junior"  # intern and junior alike: Junior
    assert levels.badge(job("Backend Developer", "Himalayas", "Entry-level"), BEGINNER) == "Junior"
    welcome = replace(job("Python vývojář"), description="Pozice je vhodná i pro absolventy.")
    assert levels.badge(welcome, BEGINNER) == "Junior"
    assert levels.badge(job("Senior Python dev"), BEGINNER) == ""  # not the user's level: no mark
    assert levels.badge(job("Mid Python dev"), Settings(levels=["mid"])) == "Mid"
    assert levels.badge(job("Junior Python dev"), Settings(levels=[])) == "Junior"  # none chosen counts as junior

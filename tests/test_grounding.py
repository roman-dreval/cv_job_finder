from dataclasses import replace

import pytest

from job_finder import grounding
from job_finder.settings import Settings
from job_finder.sources import Job

S = Settings(cv_path="cv.md", skills=["Python", "SQL", "Git", "Docker"], main_skill="Python", levels=["intern", "junior"])


def ad(title, description="", source="s", level=""):
    return Job(url="u", source=source, title=title, company="c", city="", published="2026-10-01",
               description=description, level=level)


def test_technologies_are_found_strictly():
    assert grounding.technologies("C# and .NET, SQL") == {"C#/.NET", "SQL"}
    assert "C/C++" in grounding.technologies("C++17")
    assert "C/C++" not in grounding.technologies("Junior C# Developer")  # C# is not C
    assert grounding.technologies("Our R&D team will go to market, grade C.") == set()
    assert grounding.technologies("2+ years of experience, fluent English, a degree") == set()  # not technologies


def test_czech_word_forms_count():
    czech = ("Must-have: Znalost programování v\xa0Pythonu, zkušenosti s\xa0používáním Gitu, práce s Dockerem, "
             "Linuxovým shellem, programování v\xa0Céčku a Javou.")
    assert {"Python", "Git", "Docker", "Linux", "C/C++", "Java"} <= grounding.technologies(czech)
    assert grounding.technologies("zkušenost s JavaScriptem") & {"Java", "JavaScript"} == {"JavaScript"}
    assert grounding.technologies("Pracujeme s daty a reporty.") == set()  # ordinary Czech words stay words


def test_spans_say_where_technologies_are_written():
    text = "Zkušenosti s Pythonem a C#, znalost Javascriptu výhodou; REST API."
    assert [(text[start:end], name) for start, end, name in grounding.spans(text)] == [
        ("Pythonem", "Python"), ("C#", "C#/.NET"), ("Javascriptu", "JavaScript"), ("REST", "REST API"),
        ("API", "REST API")]
    assert grounding.spans("Pracujeme s daty.") == []


def test_databases_mean_sql():
    assert grounding.technologies("knowledge of relational databases") == {"SQL"}
    assert grounding.technologies("práce s databázemi") == {"SQL"}


def test_what_the_cv_is_still_learning_is_no_skill():
    cv = "Python developer.\nIn progress, NOT to be presented as done: pytest, Docker Compose"
    assert grounding.cv_technologies(cv) == {"Python"}


def test_tags_are_the_users_skills_the_ad_mentions():
    skill_list = ["Git", "SQL", "Python"]
    assert grounding.tags(ad("Junior PYTHON developer", "Znalost T-SQL"), skill_list) == ["SQL", "Python"]
    assert grounding.tags(ad("DevOps", "GitLab CI, MySQL"), skill_list) == []  # GitLab is not Git, MySQL not SQL
    assert grounding.tags(ad("Python developer"), []) == []


def test_tags_know_dictionary_spellings_and_custom_skills():
    job = ad("Backend", "REST API on Node.js with 1C integration, k8s")
    assert grounding.tags(job, ["Node.js", "REST API", "1C", "Kubernetes", "Go"]) == [
        "Node.js", "REST API", "1C", "Kubernetes"]


def test_tags_know_czech_and_slovak_words():
    job = ad("Tester", "Programování v Pythonu, zkušenost s verzovacími nástroji a automatizovaným testováním, "
                       "základní znalost síťových protokolů. Základy sieťovania, databáze.")
    assert grounding.tags(job, ["Python", "Git", "Testing", "Networking", "SQL", "Docker"]) == [
        "Python", "Git", "Testing", "Networking", "SQL"]


def test_tags_look_only_for_the_users_skills(monkeypatch):
    # Running the whole dictionary over every description froze Save and slowed every refresh
    monkeypatch.setattr(grounding.insights, "find", lambda text: pytest.fail("the whole dictionary was run"))
    monkeypatch.setattr(grounding.settings, "detect_skills", lambda text: pytest.fail("the whole dictionary was run"))
    assert grounding.tags(ad("Backend", "We use k8s and Python"), ["Kubernetes"]) == ["Kubernetes"]
    assert grounding.tags(ad("Backend", "Java only"), ["Python", "1C"]) == []


def test_a_long_english_ad_is_not_searched_for_czech_endings(monkeypatch):
    # Looking for the endings is the slow part of sorting, and most ads are English
    long = "We build services in Python and Go. " * 30
    monkeypatch.setattr(grounding, "_CZECH_ENDINGS", None)  # touching it would fail
    assert grounding.tags(ad("Backend", long), ["Python", "Kotlin"]) == ["Python"]


# The card: the main skill and the user's level put a job in the list (spec section 29)

def test_a_job_with_the_main_skill_and_the_users_level_is_in_the_list():
    card = grounding.card(ad("Junior Backend Developer", "Python, SQL and Docker."), S)
    assert card == {"score": 3, "tags": ["Python", "SQL", "Docker"], "level": "Junior: named in the title",
                    "badge": "Junior"}


def test_without_the_main_skill_or_the_level_a_job_is_not_listed():
    no_python = grounding.card(ad("Junior Java Developer", "Java, SQL and Docker."), S)
    assert (no_python["score"], no_python["tags"]) == (0, ["SQL", "Docker"])  # the skills it names stay on the card
    senior = grounding.card(ad("Senior Python Developer", "Python and SQL."), S)
    assert (senior["score"], senior["level"]) == (0, "Senior: named in the title")
    no_level = grounding.card(ad("Python Developer", "Python and SQL."), S)
    assert (no_level["score"], no_level["level"]) == (0, "")


def test_the_level_may_come_from_the_site_or_the_ads_words():
    himalayas = grounding.card(ad("Backend Developer", "Python.", "Himalayas", "Entry-level"), S)
    assert (himalayas["score"], himalayas["level"]) == (1, "Entry-level: Himalayas says so")
    welcome = grounding.card(ad("Python vývojář", "Programování v Pythonu. Pozice je vhodná i pro absolventy."), S)
    assert (welcome["score"], welcome["level"]) == (1, "Intern, junior: the ad says «vhodná i pro absolventy»")


def test_the_main_skill_counts_in_czech_and_another_main_skill_works_too():
    assert grounding.card(ad("Junior vývojář", "Vývoj v Pythonu a práce s Gitem."), S)["score"] == 2
    java = replace(S, skills=["Java", "SQL"], main_skill="Java")
    assert grounding.card(ad("Junior Developer", "Java a SQL"), java)["score"] == 2
    assert grounding.card(ad("Junior Developer", "JavaScript a SQL"), java)["score"] == 0  # JavaScript is not Java

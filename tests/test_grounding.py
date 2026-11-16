from dataclasses import replace

import pytest

from job_finder import grounding
from job_finder.settings import Settings
from job_finder.sources import Job

S = Settings(cv_path="cv.md", skills=["Python"], main_skill="Python", city="Praha", remote=True,
             levels=["intern", "junior"], languages={"English": "B2", "Czech": "B1"}, education="studying",
             experience="none", areas=["Backend", "Data / analytics"])
CV = "Python developer.\nSkills: Python, SQL, FastAPI, Git.\nData modeling for weekly reports."
CPP_CV = "Junior developer. Skills: C++17, C, CMake, Git, Linux"
AD = Job(url="p", source="Jobicy", title="Junior Python Developer", company="A", city="Prague", published="",
         description="Required: Python, SQL, Git. Docker is a plus. English B2. Hybrid, Prague office.")
CSHARP_AD = Job(url="u", source="junior.guru", title="Junior C# Developer", company="A", city="Prague",
                published="2026-10-20", description="We build web apps in C# and .NET with SQL Server. Git is a plus.")


def req(*skills):
    """Requirements as the model writes them, each quoting the ad with its own words."""
    return [{"skill": skill, "quote": skill} for skill in skills]


def answer(**overrides):
    """What the model reads out of AD, every quote copied from it (spec section 27.1)."""
    base = {"work": {"about": "Backend services in Python.", "quote": "Required: Python, SQL, Git.",
                     "types": ["Backend"]},
            "languages": [{"language": "English", "quote": "English B2", "level": "B2", "required": True}],
            "conditions": [{"kind": "workplace", "quote": "Hybrid, Prague office"}],
            "must_have": req("Python", "SQL", "Git"),
            "nice_to_have": [{"skill": "Docker", "quote": "Docker is a plus"}]}
    return {**base, **overrides}


def verdict(extraction, job=AD, cv=CV, s=S):
    return grounding.verdict(extraction, job, cv, s)


def marks(items):
    return [(item["skill"], item["match"]) for item in items]


def asks(result):
    return [(ask["kind"], ask["mark"]) for ask in result["asks"]]


def with_text(text, job=AD):
    return replace(job, description=f"{job.description} {text}")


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


# Skills: the program matches each requirement of the ad with the CV (spec sections 23, 27.3)

def test_the_program_matches_each_requirement_with_the_cv():
    ad = with_text("Python, Java or Go. Python and Kafka. Django. Kubernetes.")
    result = verdict(answer(must_have=req("Python, Java or Go", "Python and Kafka", "Django", "Kubernetes")), ad)
    assert marks(result["must"]) == [("Python, Java or Go", "yes"),  # one of the alternatives is enough
                                     ("Python and Kafka", "similar"),  # a part of it
                                     ("Django", "similar"),  # FastAPI is in the same group
                                     ("Kubernetes", "no")]
    cpp = verdict(answer(must_have=[{"skill": "C# programming (similar to C++)", "quote": "C#"},
                                    {"skill": "Git", "quote": "Git"}]), CSHARP_AD, cv=CPP_CV)
    assert marks(cpp["must"]) == [("C# programming (similar to C++)", "no"), ("Git", "yes")]  # only what the ad names


def test_a_skill_outside_the_dictionary_is_looked_for_in_one_line_of_the_cv():
    ad = replace(AD, title="Junior Developer",
                 description="Data modeling and reporting concepts. Experimentation. Modeling of weather.")
    result = verdict(answer(must_have=req("Data modeling", "data modeling and reporting concepts", "Experimentation",
                                          "modeling of weather")), ad)
    assert marks(result["must"]) == [("Data modeling", "yes"), ("data modeling and reporting concepts", "yes"),
                                     ("Experimentation", "no"), ("modeling of weather", "no")]


def test_what_is_not_a_requirement_to_check_is_left_out():
    items = ["Python", "debugging and code review", "Debugging", "ability to explain results",
             "Bachelor's degree in CS", "Fluent English", "analytical thinking", "3+ years Python", "teamwork",
             "Vue.js", "Economics, finance or another quantitative field"]
    result = verdict(answer(must_have=req(*items), nice_to_have=[]), with_text(". ".join(items)))
    assert marks(result["must"]) == [("Python", "yes"), ("Vue.js", "no")]


def test_a_requirement_not_quoted_from_the_ad_is_left_out():
    result = verdict(answer(must_have=req("Python", "Vue.js", "teamwork", "3+ years Python") + [
        {"skill": "Django (has FastAPI)", "quote": "Django"}], nice_to_have=[]), with_text("Django"))
    # Vue.js isn't in this ad: the quote check drops it, as the dictionary did before (spec section 27.2)
    assert marks(result["must"]) == [("Python", "yes"), ("Django (has FastAPI)", "similar")]


def test_technologies_in_the_title_are_must_haves():
    sarvify = replace(AD, title="Intern - HTML/CSS JS Python", description="Python, REST APIs, Git.")
    result = verdict(answer(must_have=req("Python", "Git"), nice_to_have=[]), sarvify)
    assert marks(result["must"]) == [
        ("Python", "yes"), ("Git", "yes"), ("JavaScript", "no"), ("HTML/CSS", "no")]  # the model left them out
    assert result["verdict"] == "Apply"


def test_what_the_cv_is_still_learning_is_no_skill():
    cv = CV + "\nIn progress, NOT to be presented as done: pytest, Docker Compose"
    result = verdict(answer(must_have=req("Python", "pytest")), with_text("pytest"), cv=cv)
    assert marks(result["must"])[1] == ("pytest", "no")
    assert "Testing" not in grounding.cv_technologies(cv)


def test_the_school_name_is_no_knowledge():
    cv = CV + "\n### University of Finance and Administration, Prague"
    result = verdict(answer(must_have=req("Python", "Finance knowledge")), with_text("Finance knowledge."), cv=cv)
    assert marks(result["must"])[1] == ("Finance knowledge", "no")


def test_a_requirement_of_a_czech_ad_stays_even_when_the_dictionary_cant_find_it():
    czech = replace(AD, description="Musí tě bavit statistika a datová analýza. Python.")
    result = verdict(answer(must_have=[{"skill": "Python", "quote": "Python"},
                                       {"skill": "Statistics", "quote": "statistika"}]), czech)
    assert marks(result["must"]) == [("Python", "yes"), ("Statistics", "no")]


def test_markdown_is_taken_out_of_the_about_line():
    work = {**answer()["work"], "about": "Builds **Python** services with `FastAPI`."}
    assert verdict(answer(work=work))["about"] == "Builds Python services with FastAPI."


# The verdict: the author's three answers (spec section 27.3)

def test_your_kind_of_work_in_your_languages_is_apply():
    r = verdict(answer())
    assert (r["verdict"], r["score"], r["reason"]) == ("Apply", 9, "3 of 3 must-haves · 0 of 1 nice-to-haves")
    assert asks(r) == [("language", "ok"), ("workplace", "info")]


def test_the_score_follows_the_skills():
    assert verdict(answer(), cv=CV + "\nDocker")["score"] == 10  # share 1.0
    no_nice = answer(nice_to_have=[])
    assert [verdict(no_nice, cv=cv)["score"] for cv in ("Python and SQL", "Python only", "Waiter")] == [9, 8, 7]
    two = answer(must_have=req("Python", "SQL"), nice_to_have=[])
    assert verdict(two)["score"] == 8  # fewer than three must-haves: at most 8


def test_not_your_kind_of_work():
    for types in (["Teaching"], ["Consulting / finance", "Data / analytics"], ["Mobile"]):
        r = verdict(answer(work={**answer()["work"], "types": types}))
        assert (r["verdict"], r["score"]) == ("Not for you", 2)
    # The main kind of work decides (the model writes it first): a penetration tester at a consultancy is IT work
    for types in (["Security", "Consulting / finance"], ["Data / analytics", "Sales / marketing / customer service"]):
        assert verdict(answer(work={**answer()["work"], "types": types}), s=replace(S, areas=["Security", "Data / analytics"]))[
            "verdict"] == "Apply"
    assert verdict(answer(work={**answer()["work"], "types": ["Teaching"]}))["reason"] == \
        "Not your kind of work: Teaching — Backend services in Python."
    assert verdict(answer(work={**answer()["work"], "types": ["Other IT"]}))["verdict"] == "Apply"


def test_a_language_far_above_yours_is_a_maybe():
    ad = with_text("Výbornou znalost českého jazyka.")
    czech = [{"language": "Czech", "quote": "Výbornou znalost českého jazyka", "level": "native", "required": False}]
    r = verdict(answer(languages=czech), ad)  # the model's level and "required" are not trusted
    assert (r["verdict"], r["score"]) == ("Maybe", 6)
    assert r["reason"] == "Requires Czech C1 · you: B1 — «Výbornou znalost českého jazyka»"
    one_above = [{"language": "Czech", "quote": "Czech B2", "level": "B2", "required": True}]
    assert [a["mark"] for a in verdict(answer(languages=one_above), with_text("Czech B2"))["asks"]][0] == "warn"
    german = [{"language": "German", "quote": "German B2", "level": "B2", "required": True}]
    assert verdict(answer(languages=german), with_text("German B2"))["reason"] == \
        "Requires German B2 · you: none — «German B2»"
    welcomed = [{"language": "German", "quote": "German is a plus", "level": "B1", "required": True}]
    assert verdict(answer(languages=welcomed), with_text("German is a plus."))["verdict"] == "Apply"


def test_czech_and_slovak_count_for_each_other():
    slovak = [{"language": "Slovak", "quote": "Výborná znalosť slovenského jazyka", "level": "C1", "required": True}]
    ad = with_text("Výborná znalosť slovenského jazyka.")
    assert verdict(answer(languages=slovak), ad)["verdict"] == "Maybe"
    assert verdict(answer(languages=slovak), ad, s=replace(S, languages={"Czech": "C1"}))["verdict"] == "Apply"


def test_an_ad_in_czech_that_names_no_czech():
    ad = with_text("Řešíme úkoly v týmu, věříme v rozvoj. " * 4)
    r = verdict(answer(), ad)
    assert r["reason"] == ("The ad is in Czech and names no level: such ads usually ask for excellent Czech · "
                           "you: B1")
    assert verdict(answer(), ad, s=replace(S, languages={"English": "B2", "Czech": "B2"}))["verdict"] == "Apply"


def test_years_far_beyond_yours_is_a_maybe():
    three = [{"kind": "experience", "quote": "At least 3 years of experience"}]
    r = verdict(answer(conditions=three), with_text("At least 3 years of experience."))
    assert r["reason"] == "Requires 3+ years · you: none — «At least 3 years of experience»"
    two = [{"kind": "experience", "quote": "2 years of experience"}]
    r = verdict(answer(conditions=two), with_text("2 years of experience."))
    assert r["verdict"] == "Apply" and r["asks"][-1]["mark"] == "warn"


def test_a_role_two_levels_above_is_a_maybe():
    assert verdict(answer(), replace(AD, title="Senior Python Developer"))["reason"] == \
        "Senior role · you: intern, junior"
    medior = verdict(answer(), replace(AD, title="Medior Python Developer"))
    assert medior["verdict"] == "Apply" and ("seniority", "warn") in asks(medior)


def test_another_main_language_is_a_maybe():
    r = verdict(answer(must_have=req("C#")), CSHARP_AD, cv=CPP_CV)
    assert (r["verdict"], r["reason"]) == ("Maybe", "Main language C#/.NET isn't in your CV")
    fnz = replace(AD, title="Graduate Analyst Developer", description="Znalost C#, Java nebo C++.")
    r = verdict(answer(must_have=[], nice_to_have=req("C#", "Java", "C++")), fnz)
    assert (r["verdict"], r["score"]) == ("Maybe", 5)  # only welcomed, still the job's languages
    assert r["reason"] == "None of the job's languages is in your CV: Java, C#/.NET, C/C++"


def test_the_ads_languages_count_even_when_the_model_lists_cv_skills():
    emetlab = replace(AD, title="Junior Software Engineer",
                      description="You write Python, C#, TypeScript or JavaScript. Networking and tests.")
    # The model listed only some of the ad's skills
    result = verdict(answer(must_have=[{"skill": "Networking (TCP/IP sockets)", "quote": "Networking"}],
                            nice_to_have=[]), emetlab, cv=CPP_CV)
    assert result["verdict"] == "Maybe"
    assert result["reason"] == "None of the job's languages is in your CV: Python, C#/.NET, JavaScript, TypeScript"
    assert verdict(answer(), emetlab)["verdict"] == "Apply"  # Python is in this CV


def test_a_quote_the_ad_doesnt_have_counts_for_nothing():
    plain = replace(AD, title="Junior Developer")  # no technology in the title to become a must-have
    r = verdict(answer(languages=[{"language": "German", "quote": "German C1", "level": "C1", "required": True}],
                       must_have=req("Kubernetes")), plain)
    assert r["verdict"] == "Apply" and r["must"] == []
    assert r["reason"] == "The ad names no concrete requirements: read it before applying"


def test_other_conditions_are_warnings_with_quotes():
    ad = with_text("Státní občanství ČR. Unpaid internship. Office in Bratislava. Bachelor's degree. Full-time.")
    conditions = [{"kind": "citizenship", "quote": "Státní občanství ČR"},
                  {"kind": "pay", "quote": "Unpaid internship"}, {"kind": "workplace", "quote": "Office in Bratislava"},
                  {"kind": "education", "quote": "Bachelor's degree"}, {"kind": "hours", "quote": "Full-time"}]
    r = verdict(answer(conditions=conditions), ad)
    assert r["verdict"] == "Apply" and r["reason"].endswith(" · ⚠ Requires Czech citizenship")
    assert asks(r)[1:] == [("citizenship", "warn"), ("pay", "warn"), ("workplace", "warn"), ("education", "warn"),
                           ("hours", "info")]
    assert r["asks"][1] == {"kind": "citizenship", "text": "", "quote": "Státní občanství ČR", "mark": "warn"}


def test_a_citizenship_the_ad_only_doesnt_discriminate_by_is_no_warning():
    line = "We don't discriminate based on national origin or citizenship"
    r = verdict(answer(conditions=[{"kind": "citizenship", "quote": line}]), with_text(line + "."))
    assert asks(r)[1:] == [("citizenship", "info")] and "⚠" not in r["reason"]
    permit = "Applicants must be eligible to work in the Czech Republic"
    r = verdict(answer(conditions=[{"kind": "citizenship", "quote": permit}]), with_text(permit + "."))
    assert asks(r)[1:] == [("citizenship", "info")]  # a work permit is no citizenship


def test_an_odd_answer_still_gets_a_verdict():
    for odd in ({}, {"work": "x", "languages": "Czech", "conditions": None, "must_have": [None, 5]},
                {"work": {"types": []}}, {"work": {"types": ["Nonsense"]}}):
        assert verdict(odd)["verdict"] == "Apply"  # nothing it can check: Other IT, no doubts


def test_profile_levels_in_any_spelling():
    czech = [{"language": "Czech", "quote": "Výbornou znalost českého jazyka", "level": "C1", "required": True}]
    ad = with_text("Výbornou znalost českého jazyka.")
    assert verdict(answer(languages=czech), ad, s=replace(S, languages={"Czech": "c1 "}))["verdict"] == "Apply"
    assert verdict(answer(languages=czech), ad, s=replace(S, languages={"Czech": "Native"}))["verdict"] == "Apply"


def test_older_readers_get_their_fields():
    r = verdict(answer())
    assert (r["have"], r["missing"], r["summary"]) == (["Python", "SQL", "Git"], ["Docker"], r["about"])
    assert r["extraction"] == answer()


def test_an_ad_asking_for_students_is_no_degree_warning():
    line = "Studying for a Degree in Computer Science or similar"
    r = verdict(answer(conditions=[{"kind": "education", "quote": line}]), with_text(line + "."))
    assert asks(r)[1:] == [("education", "info")]  # the profile is studying: what the ad asks
    r = verdict(answer(conditions=[{"kind": "education", "quote": line}]), with_text(line + "."),
                s=replace(S, education="none"))
    assert asks(r)[1:] == [("education", "warn")]


def ad(title, description=""):
    return Job(url="u", source="s", title=title, company="c", city="", published="2026-10-01",
               description=description)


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

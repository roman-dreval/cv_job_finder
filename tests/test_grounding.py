from dataclasses import replace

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


def facts(**overrides):
    """What the model takes out of an ad, without the CV (spec sections 21.2, 23)."""
    base = {"areas": ["Backend"], "seniority": "junior", "min_years": 0, "degree": "none", "students_welcome": False,
            "languages": [{"language": "English", "level": "B2"}], "workplace": "hybrid", "place": "Prague",
            "must_have": ["Python", "SQL", "Git"], "nice_to_have": ["Docker"], "about": "Backend services in Python."}
    return {**base, **overrides}


def verdict(extraction, job=AD, cv=CV, s=S):
    return grounding.verdict(extraction, job, cv, s)


def marks(items):
    return [(item["skill"], item["match"]) for item in items]


def condition(result, name):
    return next(c for c in result["conditions"] if c["name"] == name)


def with_text(text, job=AD):
    return replace(job, description=f"{job.description} {text}")


def test_technologies_are_found_strictly():
    assert grounding.technologies("C# and .NET, SQL") == {"C#/.NET", "SQL"}
    assert "C/C++" in grounding.technologies("C++17")
    assert "C/C++" not in grounding.technologies("Junior C# Developer")  # C# is not C
    assert grounding.technologies("Our R&D team will go to market, grade C.") == set()
    assert grounding.technologies("2+ years of experience, fluent English, a degree") == set()  # not technologies


def test_facts_tell_the_model_what_the_ad_names():
    assert grounding.facts(CSHARP_AD) == ("Technologies a program found written in this ad (it doesn't know "
                                          "whether they are required): C#/.NET, SQL, Git.")


def test_facts_when_the_ad_names_no_known_technology():
    vague = Job(url="v", source="Jobicy", title="Junior Developer", company="A", city="", published="",
                description="Join our friendly team and grow with us.")
    assert "no known technologies" in grounding.facts(vague)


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


def test_a_strong_fit():
    result = verdict(facts())
    # must-haves 3 of 3 (80 % of the share), nice-to-haves 0 of 1 (20 %): 0.8
    assert (result["verdict"], result["score"]) == ("Strong fit", 8)
    assert result["reason"] == "3 of 3 must-haves · 0 of 1 nice-to-haves · all conditions met"
    assert all(c["ok"] for c in result["conditions"])
    assert [c["name"] for c in result["conditions"]] == ["Degree", "Experience", "Level", "Language", "Citizenship",
                                                         "Location", "Area"]
    assert (result["have"], result["missing"], result["risks"]) == (["Python", "SQL", "Git"], ["Docker"], [])
    assert result["extraction"] == facts() and result["about"] == "Backend services in Python."


def test_skills_set_the_band():
    assert verdict(facts(), cv=CV + "\nDocker")["score"] == 10
    assert verdict(facts(nice_to_have=["Django"]), with_text("Django"))["score"] == 9  # FastAPI is similar
    half = verdict(facts(must_have=["Python", "Kubernetes"], nice_to_have=[]), with_text("Kubernetes"))
    assert (half["verdict"], half["score"]) == ("Worth a try", 6)  # 2 of 4
    few = facts(must_have=["Python", "Kubernetes", "Rust", "Go"], nice_to_have=[])
    result = verdict(few, with_text("Kubernetes, Rust, Go"))
    assert (result["verdict"], result["score"], result["reason"]) == ("Stretch", 4, "1 of 4 must-haves")


def test_nice_to_haves_give_a_fifth():
    many = ["Docker", "Kubernetes", "Kafka", "Redis", "AWS", "Terraform", "Airflow", "Spark"]
    result = verdict(facts(nice_to_have=many), with_text(", ".join(many)))
    assert (result["verdict"], result["score"]) == ("Strong fit", 8)  # all must-haves: 0.8 whatever is missing
    one_short = verdict(facts(must_have=["Python", "SQL", "Git", "Kubernetes"], nice_to_have=[]),
                        with_text("Kubernetes"))
    assert (one_short["verdict"], one_short["score"]) == ("Strong fit", 8)  # 3 of 4, no nice-to-haves: 0.75


def test_one_or_two_requirements_are_too_few_for_a_strong_fit():
    result = verdict(facts(must_have=["Python", "SQL"], nice_to_have=[]))
    assert (result["verdict"], result["score"]) == ("Worth a try", 7)
    assert result["reason"] == "Only 2 requirements named: read the ad before applying"
    assert verdict(facts(must_have=["Python"], nice_to_have=[]))["reason"] == \
        "Only 1 requirement named: read the ad before applying"


def test_the_program_matches_each_requirement_with_the_cv():
    ad = with_text("Python, Java or Go. Python and Kafka. Django. Kubernetes.")
    result = verdict(facts(must_have=["Python, Java or Go", "Python and Kafka", "Django", "Kubernetes"]), ad)
    assert marks(result["must"]) == [("Python, Java or Go", "yes"),  # one of the alternatives is enough
                                     ("Python and Kafka", "similar"),  # a part of it
                                     ("Django", "similar"),  # FastAPI is in the same group
                                     ("Kubernetes", "no")]
    cpp = verdict(facts(must_have=["C# programming (similar to C++)", "Git"]), CSHARP_AD, cv=CPP_CV)
    assert marks(cpp["must"]) == [("C# programming (similar to C++)", "no"), ("Git", "yes")]  # only what the ad names
    old = verdict(facts(must_have=[{"skill": "Python", "match": "no"}]))  # an answer from before 1.5.0
    assert marks(old["must"]) == [("Python", "yes")]


def test_a_skill_outside_the_dictionary_is_looked_for_in_one_line_of_the_cv():
    result = verdict(facts(must_have=["Data modeling", "data modeling and reporting concepts", "Experimentation",
                                      "modeling of weather"]), replace(AD, title="Junior Developer"))
    assert marks(result["must"]) == [("Data modeling", "yes"), ("data modeling and reporting concepts", "yes"),
                                     ("Experimentation", "no"), ("modeling of weather", "no")]


def test_what_is_not_a_requirement_to_check_is_left_out():
    result = verdict(facts(must_have=["Python", "debugging and code review", "Debugging", "ability to explain results",
                                      "Bachelor's degree in CS", "Fluent English", "analytical thinking",
                                      "3+ years Python", "teamwork", "Vue.js",
                                      "Economics, finance or another quantitative field"], nice_to_have=[]))
    assert marks(result["must"]) == [("Python", "yes"), ("Vue.js", "no")]  # Vue.js stays: missing, not left out


def test_databases_mean_sql():
    assert grounding.technologies("knowledge of relational databases") == {"SQL"}
    assert grounding.technologies("práce s databázemi") == {"SQL"}


def test_no_concrete_requirements():
    result = verdict(facts(must_have=[], nice_to_have=[]), replace(AD, title="Junior Developer"))
    assert (result["verdict"], result["score"]) == ("Worth a try", 6)
    assert result["reason"] == "The ad names few concrete requirements: read it before applying"


def test_a_required_degree_rules_out():
    master = facts(degree="master")
    result = verdict(master, with_text("An MSc in Mathematics is required."))
    assert (result["verdict"], result["score"], result["reason"]) == ("Out of reach", 2, "Requires a Master's degree")
    assert condition(result, "Degree") == {"name": "Degree", "ok": False, "reason": "Requires a Master's degree",
                                           "detail": "Master's degree required · you: studying, no degree yet"}
    assert condition(verdict(master), "Degree")["ok"]  # the ad never says it: the model's guess
    assert condition(verdict(master, with_text("Vyžadujeme Ing. titul.")), "Degree")["ok"] is False  # Czech master
    bachelor = facts(degree="bachelor")
    assert not condition(verdict(bachelor, with_text("VŠ vzdělání")), "Degree")["ok"]
    welcome = facts(degree="bachelor", students_welcome=True)
    assert condition(verdict(welcome, with_text("A university degree, students welcome")), "Degree")["ok"]
    assert condition(verdict(master, with_text("MSc required"), s=replace(S, education="master")), "Degree")["ok"]


def test_years_of_experience():
    three = facts(min_years=3)
    result = verdict(three, with_text("3+ years of commercial experience"))
    assert (result["verdict"], result["reason"]) == ("Out of reach", "Requires 3+ years of experience")
    assert condition(result, "Experience")["detail"] == "3+ years · you: none"
    assert condition(verdict(three), "Experience")["ok"]  # no years in the ad: the model's guess
    assert condition(verdict(three, with_text("praxe 3 roky")), "Experience")["ok"] is False  # Czech
    two_years = replace(S, experience="1-2")
    assert condition(verdict(three, with_text("3+ years"), s=two_years), "Experience")["ok"]  # one year short is ok
    assert condition(verdict(facts(min_years=1), with_text("1 year")), "Experience")["ok"]


def test_the_level_of_the_role():
    untitled = replace(AD, title="Python Developer")  # the title names no level: the model's word counts
    assert not condition(verdict(facts(seniority="senior"), untitled), "Level")["ok"]
    assert condition(verdict(facts(seniority="mid"), untitled), "Level")["ok"]  # one step up is worth a try
    director = replace(AD, title="Engineering Director - Business Data")
    result = verdict(facts(seniority="junior"), director)
    assert (result["verdict"], result["reason"]) == ("Out of reach", "Lead role")
    assert condition(result, "Level")["detail"] == "Lead · you: intern, junior"
    senior = replace(AD, title="Senior Backend Developer (.NET)")
    assert not condition(verdict(facts(), senior), "Level")["ok"]
    welcome = replace(AD, title="Junior Developer (Mid/Senior welcome)")
    assert condition(verdict(facts(seniority="senior"), welcome), "Level")["ok"]  # the title says junior
    students = replace(AD, title="Product Integration Specialist (pro studenty VŠ)")
    assert condition(verdict(facts(seniority="not stated"), students), "Level")["detail"] == "Not stated"


def spoken(text, *names):
    """The Language condition when the model says the ad needs these languages at a native level (it often
    does) and the ad's text is this."""
    extraction = facts(languages=[{"language": name, "level": "native"} for name in names])
    return condition(verdict(extraction, replace(AD, description=text)), "Language")


def test_the_level_of_a_language_is_read_from_the_ad():
    result = verdict(facts(languages=[{"language": "Czech", "level": "native"}]),
                     replace(AD, description="Czech C1 required.\nEnglish B2 is a plus."))
    assert (result["verdict"], result["reason"]) == ("Out of reach", "Requires Czech C1")
    assert condition(result, "Language")["detail"] == "Czech C1 · you: B1"
    assert spoken("Fluent English (C1).", "English")["detail"] == "English C1"  # B2 is one level short: fine
    assert spoken("Hledáme plynulou češtinu.", "Czech")["detail"] == "Czech B2"
    assert spoken("Dobrou angličtinu a plynulou češtinu.", "English", "Czech")["detail"] == "English B1, Czech B2"
    assert spoken("Základní angličtinu pro dokumentaci.", "English")["detail"] == "English A2"
    assert spoken("Pracovní komunikace v angličtině.", "English")["detail"] == "English B1"
    native = spoken("Native English speaker wanted.", "English")
    assert (native["ok"], native["detail"]) == (False, "English native · you: B2")
    assert spoken("German is required.", "German")["detail"] == "German · you: not listed"
    assert spoken("English, Czech", "english")["detail"] == "English"  # no level word: the language itself


def test_a_language_the_ad_doesnt_require_is_no_condition():
    assert spoken("We are a friendly team.", "German")["detail"] == "Not asked"  # the model's guess
    assert spoken("Němčina – není podmínkou, ale je vítanou výhodou.", "German")["detail"] == "Not asked"
    assert spoken("Spolupracujete s kolegy v Německu.", "German")["detail"] == "Not asked"  # a country
    assert spoken("Jazyk vylepšíte s rodilými mluvčími na lekcích angličtiny.", "English")["detail"] == "English"
    assert spoken("Based in the Czech Republic.", "Czech")["detail"] == "Not asked"
    assert condition(verdict(facts(languages=[])), "Language")["detail"] == "Not asked"


def test_czech_and_slovak_count_for_each_other():
    assert spoken("Domluvíš se česky nebo slovensky.", "Czech", "Slovak")["ok"]
    assert spoken("Czech or Slovak – advanced level.", "Czech or Slovak")["detail"] == "Czech B2 or Slovak B2"


def test_a_required_citizenship_is_a_warning():
    bis = replace(AD, description="Required: Python, SQL, Git. Trestní bezúhonnost. Státní občanství ČR.")
    result = verdict(facts(citizenship="Czech", nice_to_have=[]), bis)  # Docker isn't in this ad
    # The score stays (the profile has no citizenship to compare with); the card warns
    assert (result["verdict"], result["score"]) == ("Strong fit", 10)
    assert result["reason"] == "3 of 3 must-haves · ⚠ Requires Czech citizenship"
    assert condition(result, "Citizenship") == {"name": "Citizenship", "ok": True, "warn": True,
                                                "detail": "Czech citizenship required",
                                                "reason": "Requires Czech citizenship"}
    assert result["risks"] == ["Requires Czech citizenship"]
    eu = replace(AD, description="Python. EU citizenship is required.")
    assert condition(verdict(facts(citizenship="EU"), eu), "Citizenship")["detail"] == "EU citizenship required"
    us = replace(AD, description="The candidate must be a U.S. citizen with an active security clearance.")
    assert condition(verdict(facts(citizenship="US"), us), "Citizenship")["reason"] == "Requires US citizenship"
    brno = verdict(facts(citizenship="Czech", workplace="office", place="Brno"), bis)
    assert brno["reason"] == "An office in Brno"  # out of reach anyway: the first rule-out says why


def test_citizenship_only_counts_when_the_ad_asks_for_it():
    boilerplate = replace(AD, description="We don't discriminate based on race, religion, national origin, "
                                          "citizenship or age. Python and SQL.")
    assert condition(verdict(facts(citizenship="US"), boilerplate), "Citizenship")["detail"] == "Not asked"
    czech = replace(AD, description="Zaměstnáváme lidi bez ohledu na původ, náboženství nebo občanství.")
    assert condition(verdict(facts(citizenship="Czech"), czech), "Citizenship")["detail"] == "Not asked"
    assert condition(verdict(facts(citizenship="none")), "Citizenship")["detail"] == "Not asked"
    assert not condition(verdict(facts()), "Citizenship")["warn"]  # an answer from before 1.6.0


def test_the_place_of_work():
    assert condition(verdict(facts(workplace="remote", place="Europe")), "Location")["ok"]
    us = verdict(facts(workplace="remote", place="the US"))
    assert (us["verdict"], us["reason"]) == ("Out of reach", "Remote only for the US")
    assert not condition(verdict(facts(workplace="office", place="Brno")), "Location")["ok"]
    assert condition(verdict(facts(workplace="office", place="Praha 7")), "Location")["ok"]
    # The country next to the city doesn't make an office in another city fine
    assert not condition(verdict(facts(workplace="hybrid", place="Kladno, Czech Republic")), "Location")["ok"]
    assert condition(verdict(facts(workplace="office", place="Praha, Czech Republic")), "Location")["ok"]
    assert condition(verdict(facts(workplace="office", place="Czech Republic")), "Location")["ok"]  # no city
    office_wanted = replace(S, remote=False)
    assert not condition(verdict(facts(workplace="remote", place=""), s=office_wanted), "Location")["ok"]
    assert condition(verdict(facts(workplace="not stated", place="")), "Location")["detail"] == "Not stated"


def test_another_area_is_kept_aside():
    qa = verdict(facts(areas=["QA / testing"]))
    assert (qa["verdict"], qa["score"], qa["reason"]) == ("Other area", 3, "QA / testing isn't one of your areas")
    assert condition(verdict(facts(areas=["Other IT"])), "Area")["ok"]
    assert verdict(facts(areas=["Not IT"]))["reason"] == "Not an IT job"
    assert condition(verdict(facts(areas=["Full-stack"])), "Area")["ok"]  # Backend covers it
    frontend = replace(S, areas=["Full-stack"])
    assert condition(verdict(facts(areas=["Frontend"]), s=frontend), "Area")["ok"]
    # A job between two areas fits if one of them is yours (Python integrations of 3D printers)
    mixed = verdict(facts(areas=["Embedded / hardware", "Backend"]))
    assert condition(mixed, "Area") == {"name": "Area", "ok": True, "detail": "Embedded / hardware, Backend",
                                        "reason": ""}
    assert condition(verdict({**facts(), "area": "Backend"} | {"areas": []}), "Area")["ok"]  # an older answer
    both = verdict(facts(areas=["QA / testing"], degree="phd"), with_text("PhD required"))
    assert (both["verdict"], both["score"]) == ("Out of reach", 2)  # a rule-out comes first
    two = verdict(facts(degree="phd", seniority="senior"), replace(with_text("PhD required"), title="Developer"))
    assert two["score"] == 1


def test_another_main_language_is_a_stretch():
    result = verdict(facts(must_have=["C#", "Git"], nice_to_have=[]), CSHARP_AD, cv=CPP_CV)
    assert (result["verdict"], result["score"]) == ("Stretch", 4)
    assert result["reason"] == "Main language C#/.NET isn't in your CV"


def test_skills_are_checked_against_the_ad_and_the_cv():
    result = verdict(facts(must_have=["Python", "Vue.js", "teamwork", "3+ years Python", "Django (has FastAPI)"],
                           nice_to_have=[]), with_text("Django"))
    # Vue.js isn't written in this ad, yet the model read it there: it stays, as missing (spec section 27.3)
    assert marks(result["must"]) == [("Python", "yes"), ("Vue.js", "no"), ("Django (has FastAPI)", "similar")]


def test_technologies_in_the_title_are_must_haves():
    sarvify = replace(AD, title="Intern - HTML/CSS JS Python", description="Python, REST APIs, Git.")
    result = verdict(facts(must_have=["Python", "Git"], nice_to_have=[]), sarvify)
    assert [(s["skill"], s["match"]) for s in result["must"]] == [
        ("Python", "yes"), ("Git", "yes"), ("JavaScript", "no"), ("HTML/CSS", "no")]  # the model left them out
    assert result["verdict"] == "Worth a try"


def test_languages_only_welcomed_still_are_the_jobs_languages():
    fnz = replace(AD, title="Graduate Analyst Developer", description="Znalost C#, Java nebo C++.")
    result = verdict(facts(must_have=[], nice_to_have=["C#", "Java", "C++"]), fnz)
    assert (result["verdict"], result["score"]) == ("Stretch", 4)
    assert result["reason"] == "None of the job's languages is in your CV: Java, C#/.NET, C/C++"


def test_markdown_is_taken_out_of_the_about_line():
    assert verdict(facts(about="Builds **Python** services with `FastAPI`."))["about"] == \
        "Builds Python services with FastAPI."


def test_the_ads_languages_count_even_when_the_model_lists_cv_skills():
    emetlab = replace(AD, title="Junior Software Engineer",
                      description="You write Python, C#, TypeScript or JavaScript. Networking and tests.")
    # The model listed only some of the ad's skills
    result = verdict(facts(must_have=["Git", "Networking (TCP/IP sockets)"], nice_to_have=[]), emetlab, cv=CPP_CV)
    assert (result["verdict"], result["score"]) == ("Stretch", 4)
    assert result["reason"] == "None of the job's languages is in your CV: Python, C#/.NET, JavaScript, TypeScript"
    assert verdict(facts(), emetlab)["verdict"] != "Stretch"  # Python is in this CV


def test_other_it_is_no_wildcard_next_to_another_area():
    result = verdict(facts(areas=["Machine learning / AI", "Other IT"]))
    assert (result["verdict"], result["reason"]) == ("Other area", "Machine learning / AI isn't one of your areas")


def test_what_the_cv_is_still_learning_is_no_skill():
    cv = CV + "\nIn progress, NOT to be presented as done: pytest, Docker Compose"
    result = verdict(facts(must_have=["Python", "pytest"]), with_text("pytest"), cv=cv)
    assert marks(result["must"])[1] == ("pytest", "no")
    assert "Testing" not in grounding.cv_technologies(cv)


def test_the_school_name_is_no_knowledge():
    cv = CV + "\n### University of Finance and Administration, Prague"
    assert marks(verdict(facts(must_have=["Python", "Finance knowledge"]), cv=cv)["must"])[1] == (
        "Finance knowledge", "no")


def test_a_requirement_of_a_czech_ad_stays_even_when_the_dictionary_cant_find_it():
    czech = replace(AD, description="Musí tě bavit statistika a datová analýza. Python.")
    assert marks(verdict(facts(must_have=["Python", "Statistics"]), czech)["must"]) == [
        ("Python", "yes"), ("Statistics", "no")]

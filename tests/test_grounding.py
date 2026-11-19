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
    assert result["verdict"] == "Your level"  # an intern, as the title says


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


# The group, the tags and the marks (spec section 28)

REMOTE_AD = replace(AD, city="Remote")  # the site doesn't place it in the user's city
PLAIN_AD = replace(AD, title="Python Developer", source="junior.guru")  # no level in the title, a board for beginners


def test_the_group_and_the_tags_come_from_the_ad_alone():
    r = verdict(None, s=replace(S, skills=["Python", "SQL", "Git", "Docker", "FastAPI"]))
    assert (r["verdict"], r["group"], r["rank"]) == ("Your level", "mine", 2)
    assert (r["tags"], r["score"]) == (["Python", "SQL", "Git", "Docker"], 4)
    assert r["reason"] == "Python · SQL · Git · Docker"
    assert (r["read"], r["marks"], r["must"], r["nice"], r["about"], r["extraction"]) == (False, [], [], [], "", None)
    assert r["asks"] == [{"kind": "seniority", "text": "Junior: named in the title", "quote": "", "mark": "ok"}]
    assert verdict(None, s=replace(S, skills=["Kotlin"]))["reason"] == "None of your skills is named in the ad"


def test_the_title_gives_the_group():
    r = verdict(None, PLAIN_AD)
    assert (r["verdict"], r["rank"], r["asks"][0]["text"]) == ("Level not named", 1, "Not named")
    general = verdict(None, replace(PLAIN_AD, source="Jobicy"))  # a general board, a beginner's profile
    assert (general["verdict"], general["rank"]) == ("Another level", 0)
    assert general["asks"][0]["text"] == "Not named · Jobicy isn't a board for beginners"
    senior = verdict(answer(), replace(AD, title="Senior Python Developer"))
    assert (senior["verdict"], senior["rank"]) == ("Another level", 0)
    assert senior["asks"][0] == {"kind": "seniority", "text": "Senior: named in the title · you: intern, junior",
                                 "quote": "", "mark": "doubt"}
    assert senior["marks"] == []  # the group says it already


def test_the_model_adds_a_tag_it_names_in_its_own_words():
    s = replace(S, skills=["Python", "Git"])
    czech = replace(AD, description="Python. Zkušenost se správou zdrojového kódu.")
    code = [{"skill": "Git (version control)", "quote": "Zkušenost se správou zdrojového kódu"}]
    r = verdict(answer(must_have=code, nice_to_have=[], languages=[], conditions=[]), czech, s=s)
    assert (r["tags"], r["score"]) == (["Python", "Git"], 2)
    assert r["tag_quotes"] == {"Git": "Zkušenost se správou zdrojového kódu"}
    assert verdict(None, czech, s=s)["tags"] == ["Python"]  # the dictionary alone doesn't know these words
    made_up = [{"skill": "Git", "quote": "Git is required"}]  # not the ad's words: counts for nothing
    assert verdict(answer(must_have=made_up, nice_to_have=[], languages=[], conditions=[]), czech, s=s)["tags"] == [
        "Python"]


def test_strong_facts_are_marks_with_the_ads_words():
    ad_ = with_text("Státní občanství ČR. Unpaid internship. Office in Bratislava. Bachelor's degree. Full-time. "
                    "At least 3 years of experience. German B2.", REMOTE_AD)
    conditions = [{"kind": "citizenship", "quote": "Státní občanství ČR"},
                  {"kind": "pay", "quote": "Unpaid internship"}, {"kind": "workplace", "quote": "Office in Bratislava"},
                  {"kind": "education", "quote": "Bachelor's degree"}, {"kind": "hours", "quote": "Full-time"},
                  {"kind": "experience", "quote": "At least 3 years of experience"}]
    german = [{"language": "German", "quote": "German B2", "level": "B2", "required": True}]
    r = verdict(answer(conditions=conditions, languages=german), ad_)
    assert r["marks"] == ["German B2", "Czech citizenship", "Unpaid", "Place: Office in Bratislava", "Bachelor's",
                          "3+ years"]
    assert asks(r) == [("seniority", "ok"), ("language", "doubt"), ("citizenship", "warn"), ("pay", "warn"),
                       ("workplace", "warn"), ("education", "warn"), ("hours", "info"), ("experience", "doubt")]
    assert r["asks"][1]["text"] == "German B2 · you: none"
    assert r["asks"][2] == {"kind": "citizenship", "text": "", "quote": "Státní občanství ČR", "mark": "warn"}
    assert r["asks"][-1]["text"] == "Requires 3+ years · you: none"
    assert r["risks"] == r["marks"]
    plain = verdict(None, ad_)
    assert (r["group"], r["score"], r["tags"]) == (plain["group"], plain["score"], plain["tags"])  # marks move nothing


def test_weak_facts_stay_in_the_card_only():
    one_above = [{"language": "English", "quote": "English C1", "level": "C1", "required": True}]
    r = verdict(answer(languages=one_above), with_text("English C1."))
    assert ("language", "warn") in asks(r) and r["marks"] == []
    # Experience without years or near the profile's, a degree when secondary school is enough, a district of the
    # city the site itself places the job in
    conditions = [{"kind": "experience", "quote": "Experience with testing"},
                  {"kind": "education", "quote": "SŠ nebo VŠ vzdělání"},
                  {"kind": "workplace", "quote": "Kanceláře v Karlíně"},
                  {"kind": "experience", "quote": "2 years of experience"}]
    r = verdict(answer(conditions=conditions), with_text(
        "Experience with testing. SŠ nebo VŠ vzdělání. Kanceláře v Karlíně. 2 years of experience."))
    assert asks(r)[2:] == [("experience", "warn"), ("education", "info"), ("workplace", "info"),
                           ("experience", "warn")]
    assert r["marks"] == []


def test_a_degree_is_named_as_the_ad_names_it():
    def mark(quote, **profile):
        return verdict(answer(conditions=[{"kind": "education", "quote": quote}]), with_text(quote + "."),
                       s=replace(S, **profile))["marks"]

    assert mark("Master's degree in Computer Science") == ["Master's"]
    assert mark("VŠ vzdělání minimálně Bc. stupně") == ["Bachelor's"]
    assert mark("University education in a technical field") == ["Degree"]  # a degree, no matter which
    assert mark("PhD in machine learning") == ["PhD"]
    assert mark("Bachelor's degree", education="bachelor") == []  # the profile has it
    line = "Studying for a Degree in Computer Science or similar"
    assert mark(line) == []  # the profile is studying: what the ad asks
    assert mark(line, education="none") == ["Degree"]


def test_a_place_out_of_reach_is_a_mark_only_for_a_job_listed_elsewhere():
    place = [{"kind": "workplace", "quote": "Office in Bratislava"}]
    assert verdict(answer(conditions=place), with_text("Office in Bratislava."))["marks"] == []  # the site: Prague
    assert verdict(answer(conditions=place), with_text("Office in Bratislava.", REMOTE_AD))["marks"] == [
        "Place: Office in Bratislava"]
    assert verdict(answer(), REMOTE_AD)["marks"] == []  # "Hybrid, Prague office" names the user's city
    remote = [{"kind": "workplace", "quote": "Fully remote"}]
    ad_ = with_text("Fully remote.", REMOTE_AD)
    assert verdict(answer(conditions=remote), ad_)["marks"] == []
    assert verdict(answer(conditions=remote), ad_, s=replace(S, remote=False))["marks"] == ["Place: Fully remote"]
    long = "Hybrid work environment: 3 days office 2 day home option"
    cut = verdict(answer(conditions=[{"kind": "workplace", "quote": long}]), with_text(long + ".", REMOTE_AD))
    assert cut["marks"] == ["Place: " + long[:grounding.MARK_CHARS - 1].rstrip() + "…"]
    assert cut["asks"][-1]["quote"] == long  # the card keeps the whole quote


def test_a_language_far_above_yours_is_a_mark():
    ad_ = with_text("Výbornou znalost českého jazyka.")
    czech = [{"language": "Czech", "quote": "Výbornou znalost českého jazyka", "level": "native", "required": False}]
    r = verdict(answer(languages=czech), ad_)  # the model's level and "required" are not trusted
    assert r["marks"] == ["Czech C1"]
    assert r["asks"][1] == {"kind": "language", "text": "Czech C1 · you: B1",
                            "quote": "Výbornou znalost českého jazyka", "mark": "doubt"}
    welcomed = [{"language": "German", "quote": "German is a plus", "level": "B1", "required": True}]
    assert verdict(answer(languages=welcomed), with_text("German is a plus."))["marks"] == []


def test_czech_and_slovak_count_for_each_other():
    slovak = [{"language": "Slovak", "quote": "Výborná znalosť slovenského jazyka", "level": "C1", "required": True}]
    ad_ = with_text("Výborná znalosť slovenského jazyka.")
    assert verdict(answer(languages=slovak), ad_)["marks"] == ["Slovak C1"]
    assert verdict(answer(languages=slovak), ad_, s=replace(S, languages={"Czech": "C1"}))["marks"] == []


def test_profile_levels_in_any_spelling():
    czech = [{"language": "Czech", "quote": "Výbornou znalost českého jazyka", "level": "C1", "required": True}]
    ad_ = with_text("Výbornou znalost českého jazyka.")
    assert verdict(answer(languages=czech), ad_, s=replace(S, languages={"Czech": "c1 "}))["marks"] == []
    assert verdict(answer(languages=czech), ad_, s=replace(S, languages={"Czech": "Native"}))["marks"] == []


def test_an_ad_in_czech_that_names_no_czech_is_a_line_of_the_card():
    ad_ = with_text("Řešíme úkoly v týmu, věříme v rozvoj. " * 4)
    r = verdict(answer(), ad_)
    assert {"kind": "language", "text": "Czech, level not stated · you: B1", "quote": "", "mark": "warn"} in r["asks"]
    assert r["marks"] == []  # most Czech ads would carry it
    fluent = verdict(answer(), ad_, s=replace(S, languages={"English": "B2", "Czech": "B2"}))
    assert ("language", "warn") not in asks(fluent)
    assert asks(verdict(None, ad_)) == [("seniority", "ok")]  # nobody has read the ad yet: nothing about languages


def test_a_level_named_in_the_text_is_a_mark():
    medior = [{"kind": "seniority", "quote": "Mediorní pozice"}]
    r = verdict(answer(conditions=medior), with_text("Mediorní pozice.", PLAIN_AD))
    assert r["marks"] == ["Mid level in the ad"] and r["asks"][-1]["text"] == "Mid level · you: intern, junior"
    assert (r["group"], r["asks"][-1]["mark"]) == ("unknown", "warn")  # the mark doesn't move the job
    senior = [{"kind": "seniority", "quote": "Senior Python Developer"}]
    r = verdict(answer(conditions=senior), replace(AD, title="Senior Python Developer"))
    assert r["marks"] == [] and r["asks"][-1]["mark"] == "doubt"  # the title's level is the group already
    mine = [{"kind": "seniority", "quote": "junior or medior"}]
    assert verdict(answer(conditions=mine), with_text("junior or medior.", PLAIN_AD))["marks"] == []


def test_work_outside_it_or_outside_your_areas_is_a_mark():
    def typed(*types, **profile):
        return verdict(answer(work={**answer()["work"], "types": list(types)}), s=replace(S, **profile))

    teaching = typed("Teaching")
    assert teaching["marks"] == ["Not IT: Teaching"]
    assert teaching["asks"][1] == {"kind": "work", "text": "Not IT: Teaching", "quote": "Required: Python, SQL, Git.",
                                   "mark": "doubt"}
    assert (teaching["group"], teaching["score"]) == ("mine", verdict(answer())["score"])  # still in its place
    assert typed("Consulting / finance", "Data / analytics")["marks"] == ["Not IT: Consulting / finance"]
    assert typed("Mobile")["marks"] == ["Not your area: Mobile"]
    # The main kind of work decides (the model writes it first): a penetration tester at a consultancy is IT work
    areas = ["Security", "Data / analytics"]
    assert typed("Security", "Consulting / finance", areas=areas)["marks"] == []
    assert typed("Data / analytics", "Sales / marketing / customer service", areas=areas)["marks"] == []
    assert typed("Other IT")["marks"] == []


def test_another_main_language_is_a_mark_before_the_model_reads_too():
    r = verdict(None, CSHARP_AD, cv=CPP_CV, s=replace(S, skills=["C/C++", "Git"]))
    assert r["marks"] == ["Stack: C#/.NET"]
    assert r["asks"][-1] == {"kind": "stack", "text": "Main language C#/.NET isn't among your skills", "quote": "",
                             "mark": "warn"}
    fnz = replace(AD, title="Graduate Analyst Developer", description="Znalost C#, Java nebo C++.")
    r = verdict(answer(must_have=[], nice_to_have=req("C#", "Java", "C++"), languages=[], conditions=[]), fnz)
    assert r["marks"] == ["Stack: Java, C#/.NET, C/C++"]
    assert r["asks"][-1]["text"] == "None of the job's languages is among your skills: Java, C#/.NET, C/C++"
    assert verdict(None)["marks"] == []  # Python is the user's


def test_the_ads_languages_count_even_when_the_model_lists_other_skills():
    emetlab = replace(AD, title="Junior Software Engineer",
                      description="You write Python, C#, TypeScript or JavaScript. Networking and tests.")
    listed = answer(must_have=[{"skill": "Networking (TCP/IP sockets)", "quote": "Networking"}], nice_to_have=[],
                    languages=[], conditions=[])
    cpp = replace(S, skills=["C/C++"])
    assert verdict(listed, emetlab, cv=CPP_CV, s=cpp)["marks"] == ["Stack: Python, C#/.NET, JavaScript, TypeScript"]
    assert verdict(listed, emetlab)["marks"] == []  # Python is in this profile


def test_a_quote_the_ad_doesnt_have_counts_for_nothing():
    plain = replace(AD, title="Junior Developer")  # no technology in the title to become a must-have
    r = verdict(answer(languages=[{"language": "German", "quote": "German C1", "level": "C1", "required": True}],
                       must_have=req("Kubernetes")), plain)
    assert (r["must"], r["marks"]) == ([], [])


def test_a_citizenship_the_ad_only_doesnt_discriminate_by_is_no_mark():
    line = "We don't discriminate based on national origin or citizenship"
    r = verdict(answer(conditions=[{"kind": "citizenship", "quote": line}]), with_text(line + "."))
    assert asks(r)[-1] == ("citizenship", "info") and r["marks"] == []
    permit = "Applicants must be eligible to work in the Czech Republic"
    r = verdict(answer(conditions=[{"kind": "citizenship", "quote": permit}]), with_text(permit + "."))
    assert asks(r)[-1] == ("citizenship", "info") and r["marks"] == []  # a work permit is no citizenship
    eu = "we require EU citizenship holders"
    assert verdict(answer(conditions=[{"kind": "citizenship", "quote": eu}]), with_text(eu + "."))["marks"] == [
        "EU citizenship"]


def test_an_odd_answer_still_gets_a_verdict():
    for odd in ({}, {"work": "x", "languages": "Czech", "conditions": None, "must_have": [None, 5]},
                {"work": {"types": []}}, {"work": {"types": ["Nonsense"]}}):
        r = verdict(odd)
        assert (r["verdict"], r["read"], r["marks"], r["types"]) == ("Your level", True, [], ["Other IT"])


def test_older_readers_get_their_fields():
    r = verdict(answer())
    assert (r["have"], r["missing"], r["summary"]) == (["Python", "SQL", "Git"], ["Docker"], r["about"])
    assert r["extraction"] == answer()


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


def test_a_fact_the_model_names_twice_is_one_mark():
    german = {"language": "German", "quote": "German B2", "level": "B2", "required": True}
    r = verdict(answer(languages=[german, german]), with_text("German B2."))
    assert r["marks"] == ["German B2"]


def test_a_long_english_ad_is_not_searched_for_czech_endings(monkeypatch):
    # Looking for the endings is the slow part of sorting, and most ads are English
    long = "We build services in Python and Go. " * 30
    monkeypatch.setattr(grounding, "_CZECH_ENDINGS", None)  # touching it would fail
    assert grounding.tags(ad("Backend", long), ["Python", "Kotlin"]) == ["Python"]


def degree_marks(quote, **profile):
    return verdict(answer(conditions=[{"kind": "education", "quote": quote}]), with_text(quote + "."),
                   s=replace(S, **profile))["marks"]


def test_the_lowest_degree_named_is_the_one_asked_for():
    assert degree_marks("Bachelor’s or Master’s degree in IT or a related field") == ["Bachelor's"]
    assert degree_marks("Undergraduate degree in a technical subject") == ["Bachelor's"]  # no graduate degree
    assert degree_marks("Graduate degree in statistics") == ["Master's"]
    assert degree_marks("Master's degree is a plus") == []  # only welcomed


def test_an_ad_for_students_asks_for_no_degree_in_any_language():
    for quote in ("Studujete VŠ se zaměřením na mechatroniku", "Current enrollment in a related BS or master’s degree",
                  "Študuješ vysokú školu"):
        assert degree_marks(quote) == [], quote


def test_less_senior_colleagues_name_no_level():
    quote = "Méně seniorním kolegům zajistíme pozvolný růst, seniorům kariérní posun"
    r = verdict(answer(conditions=[{"kind": "seniority", "quote": quote}]), with_text(quote + ".", PLAIN_AD))
    assert r["marks"] == [] and r["asks"][-1]["mark"] == "info"


def test_an_office_elsewhere_with_some_home_office_is_a_place_mark():
    for quote, marked in (("Bratislava, Slovakia (Job with occasional home office)", True),
                          ("Spolupráca možná v hybridnom ON-SITE a REMOTE režime", True),
                          ("Fully remote", False),
                          ("100% remote internship with an opportunity to work a hybrid schedule", False),
                          ("Remote-first, with an optional office in Berlin", False),
                          ("Hybrid, 2 days a week in our Prague office", False)):
        r = verdict(answer(conditions=[{"kind": "workplace", "quote": quote}]), with_text(quote + ".", REMOTE_AD))
        assert bool(r["marks"]) == marked, quote

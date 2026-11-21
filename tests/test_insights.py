from job_finder import insights
from job_finder.insights import analyze, find

NAMES = ["AWS", "Azure", "GCP", "Kubernetes", "Docker", "Terraform", "Linux", "Git", "JavaScript", "TypeScript",
         "React", "Vue", "Angular", "Java", "Go", "Rust", "PHP", "Ruby", "Kotlin", "Swift", "Scala", "Django",
         "Flask", "FastAPI", "Redis"]


def test_aliases_map_to_one_requirement():
    assert find("Kubernetes (k8s) with Helm") == {"Kubernetes"}
    assert find("cloud platforms (AWS/GCP/Azure)") == {"AWS", "GCP", "Azure", "Cloud (any)"}


def test_c_sharp_is_not_c():
    assert find("C# / .NET") == {"C#/.NET"}
    assert find("ASP.NET Core") == {"C#/.NET"}
    assert find("C/C++ programming") == {"C/C++"}


def test_common_words_are_not_requirements():
    assert find("go-to-market strategy, R&D budget, Scrum Master role, solid understanding") == {"Agile/Scrum"}


def test_experience_phrases():
    assert "Experience 2+ years" in find("3+ years of professional experience")
    assert "Experience 2+ years" in find("commercial software development experience")


def test_analyze_counts_what_the_jobs_of_the_list_name():
    # The technologies each job's ad names (grounding.technologies), the user's skills from Settings
    result = analyze([{"Python", "AWS", "Docker"}, {"Python", "AWS"}, set()], ["Python", "k8s"])
    assert (result.total, result.in_cv) == (3, {"Python", "Kubernetes"})
    assert result.required == [("AWS", 2, 0), ("Python", 2, 2), ("Docker", 1, 0)]  # green: the user's skill
    assert result.missing == [("AWS", 2), ("Docker", 1)]  # what the user's skills lack


def test_an_empty_list_counts_nothing():
    result = analyze([], ["Python"])
    assert (result.total, result.missing, result.required) == (0, [], [])


def test_lists_are_cut_to_top():
    result = analyze([set(NAMES)], [])
    assert len(NAMES) == 25 and len(result.missing) == len(result.required) == insights.TOP == 20


def test_testing_does_not_take_other_fields():
    assert find("A/B testing & causal inference") == set()
    assert find("perimeter penetration testing") == {"Security"}
    assert find("Kubernetes production experience") == {"Kubernetes"}

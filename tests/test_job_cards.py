from job_finder import job_cards


def test_the_list_says_remote_for_any_remote_place():
    assert job_cards.short_place("Remote (Albania, Andorra, Austria …)") == "Remote"
    assert job_cards.short_place("Remote: Anywhere in the World") == "Remote"
    assert job_cards.short_place("Prague") == "Prague" and job_cards.short_place("") == ""


def test_the_second_line_has_no_empty_parts():
    assert job_cards.meta_line("ACME", "Remote (Czechia)") == "ACME · Remote"
    assert job_cards.meta_line("", "Prague") == "Prague"
    assert job_cards.meta_line("ACME", "") == "ACME"
    assert job_cards.meta_line("", "") == ""

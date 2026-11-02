from job_finder import quotes

AD = ("Title: Data Engineer\nCompany: A\n\n• Výbornou znalost českého jazyka a schopnost komunikovat.\n"
      "• Znalost Python výhodou.\n• Naše produkty za zvýhodněné sazby\n"
      "• The ability to communicate in the Czech or Slovak language is required (at least level B2)\n"
      "Knowledge of German is a plus (min. A2)\nVzdělání v oboru IT je výhodou, nikoli podmínkou.")


def test_a_quote_survives_typography():
    assert quotes.found("Výbornou  znalost\xa0českého jazyka", AD)
    assert quotes.found("YouÂ speakÂ EnglishÂ fluently", "• You speak English fluently (C1)")
    assert quotes.found("Výbornou znalost … jazyka", AD)  # each part of an elided quote
    assert quotes.found("Vzdělání v oboru IT je výhodou, nikli podmínkou.", AD)  # a typo
    assert not quotes.found("Výborná znalost němčiny", AD) and not quotes.found("", AD)


def test_a_short_quote_is_found_as_a_whole_word():
    # "C#", "Go", "R": a requirement quoted by its name alone
    assert quotes.found("C#", "We build apps in C# and .NET.") and quotes.found("R", "Říká ti něco R, Python?")
    assert not quotes.found("C#", "We use C++ and C.") and not quotes.found("R", "Rust and React")


def test_the_program_decides_what_is_required():
    assert quotes.required("Výbornou znalost českého jazyka", AD)
    assert quotes.required("Czech or Slovak language is required (at least level B2)", AD)  # "zvýhodněné": another line
    assert not quotes.required("Knowledge of German is a plus (min. A2)", AD)
    assert not quotes.required("Znalost Python výhodou.", AD)
    line = "• Výborná znalost češtiny. Němčina výhodou."
    assert quotes.required("Výborná znalost češtiny", line)  # the advantage is the next sentence's
    assert not quotes.required("Němčina výhodou", line)


def test_the_level_comes_from_the_quotes_own_words():
    cases = {"Výbornou znalost českého jazyka": "C1", "Czech is required (at least level B2)": "B2",
             "Ovládáš na velmi dobré úrovni český/slovenský": "B2", "English - Upper intermediate": "B2",
             "Angličtina (Středně pokročilá)": "B1", "Native German speaker": "NATIVE", "Fluent in English": "C1",
             "Základní znalost angličtiny": "A2", "Knowledge of Czech": None}
    assert {q: quotes.level(q) for q in cases} == cases


def test_language_names_in_their_forms():
    assert [quotes.language(t) for t in ("českého jazyka", "slovenský jazyk", "angličtinu", "Python")] == [
        "Czech", "Slovak", "English", None]


def test_an_ad_written_in_czech():
    assert quotes.in_czech("Řešíme úkoly v týmu, věříme v rozvoj. " * 4)
    assert not quotes.in_czech("Hľadáme kolegu do tímu v Bratislave, ponúkame prácu z domu.")  # Slovak
    assert not quotes.in_czech("Office: Vyskočilova 1442/1b, Praha 4 – Michle.")


def test_years_in_a_quote():
    assert [quotes.years(q) for q in ("At least 3 years of working experience", "3–5 let praxe",
                                      "praxe min. 2 roky", "Praxi v oblasti testování")] == [3, 3, 2, None]

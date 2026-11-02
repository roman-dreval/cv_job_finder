# Scoring Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the model only reads an ad and quotes it; the program checks every quote and gives the author's own three
answers (Apply / Maybe / Not for you) with a 1–10 score; agreement with the author's 30 labelled ads goes from 10 to
at least 22.

**Architecture:** a new `quotes` module holds the pure checks of a quote (found in the ad, required, level, language,
Czech text, years); `llm` asks the new questions (spec 27.1, 27.8); `grounding.verdict` is rewritten around three
answers and an "asks" list, keeping its skills matching; the card shows the asks with quotes; `truth` measures the
whole chain against the author's labels.

**Tech Stack:** Python 3.12, PySide6, pytest, stdlib `difflib`. **Spec:**
`docs/superpowers/specs/2026-10-13-job-finder-design.md`, section 27 (with 21, 23, 25).

## Global Constraints

- Work on branch `scoring-redesign` (from `main`); run `.venv/Scripts/python.exe -m pytest -q` before every commit —
  a commit needs exit code 0.
- Model call: `reasoning_effort: "none"`, temperature 0, `max_tokens` 2000, strict `json_schema`; the text the model
  sees = `Title / Company / Location / Source` header + description cut at `config.MAX_DESCRIPTION_CHARS`, and quotes
  are checked against exactly that text.
- Scores: Apply = `7 + int(3 * share + 0.5)`, at most 8 with fewer than 3 must-haves; Maybe = 6 if share ≥ 0.5 else
  5; Not for you = 2. Share = 80 % must-haves + 20 % nice-to-haves (only must-haves when there are none), ✓ 1,
  ≈ 0.7, ✕ 0 (spec 23).
- Verdict names live in one place, `grounding.APPLY, MAYBE, NOT_FOR_YOU = "Apply", "Maybe", "Not for you"`, until
  the author picks the wording in Task 5.
- No new dependencies; texts of the app, code and tests in English (the guard test forbids Cyrillic in `job_finder/`
  and `tests/`; Czech words in Latin letters are fine).
- Tests never touch real data (conftest moves DB and CV) and fake `Worker.pause_check`; no lambdas holding `self` in
  Qt code.
- Write files with the Write/Edit tools, not shell heredocs (they have broken `\n` and `\uXXXX` before).
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. A quote with typography the ad doesn't have: no-break spaces, "Â" from bad encoding, curly quotes, a bullet, a
   line break — still found (Task 2 test `test_a_quote_survives_typography`).
2. An odd model answer: no `work`, empty or unknown `types`, `languages` not a list, `None` items — the verdict
   doesn't crash, unknown types count as "Other IT" (Task 4 test `test_an_odd_answer_still_gets_a_verdict`).
3. Profile levels spelled differently ("Native", "c1 ", "b2") compare like "NATIVE", "C1", "B2" (Task 4 test
   `test_profile_levels_in_any_spelling`).
4. A Slovak ad (no ě/ř/ů) asking for Slovak: Czech in the profile counts for it, and the Czech-ad rule doesn't fire
   (Task 4 test `test_czech_and_slovak_count_for_each_other`).
5. An application scored by 1.4–1.6 (`conditions`, no `asks`) opened in My applications still shows its card
   (Task 5 test `test_older_verdicts_keep_their_conditions`).

---

### Task 1: The truth set in the project and a check that measures it

**Files:**
- Create: `truth/` (not in git): `ads.json`, `page/` (the labelling page tools from the prototype)
- Modify: `.gitignore` (add `/truth/`)
- Create: `job_finder/truth.py`; Test: `tests/test_truth.py`

**Interfaces:**
- Produces: `truth.answer(score: int) -> str` ("yes" ≥ 7, "maybe" ≥ 5, else "no");
  `@dataclass TruthAd(job: Job, label: str)`; `truth.load(path: Path) -> list[TruthAd]`;
  `truth.check(ads, read: Callable[[Job], dict], judge: Callable[[dict, Job], dict]) -> dict` →
  `{"matched": int, "total": int, "misses": [(title, label, got, reason)]}`;
  `python -m job_finder.truth ADS.json [--saved ANSWERS.json]` prints `N of M match the author` and the misses.

- [ ] **Step 1: Save the truth set.** Copy `picked.json`, `labels.json`, `jobs_data.py`, `build.py`, `template.html`
  from the prototype scratchpad (`…/768681cc-…/scratchpad/truth/`) to `truth/page/`; write `truth/ads.json` = for
  each of the 30 picked URLs, the job row from the installed app's DB (`%LOCALAPPDATA%\Job Finder\jobs.db`: url,
  source, title, company, city, published, description, salary) plus `label` from `labels.json` (`job-NN` = index
  NN in `picked.json`). Check: 30 entries, labels 15 yes / 13 maybe / 2 no.
- [ ] **Step 2: Write the failing tests** in `tests/test_truth.py`:

```python
def test_scores_map_to_the_authors_answers():
    assert [truth.answer(s) for s in (10, 7, 6, 5, 4, 2)] == ["yes", "yes", "maybe", "maybe", "no", "no"]

def test_the_check_counts_agreement(tmp_path):
    path = tmp_path / "ads.json"
    path.write_text(json.dumps([{**JOB, "url": u, "label": l} for u, l in (("a", "yes"), ("b", "no"))]), "utf-8")
    ads = truth.load(path)
    report = truth.check(ads, read=lambda job: {"url": job.url},
                         judge=lambda answer, job: {"score": 8, "reason": "r"})
    assert (report["matched"], report["total"]) == (1, 2)
    assert report["misses"] == [(JOB["title"], "no", "yes", "r")]
```
  (`JOB` = a dict of the Job fields.)
- [ ] **Step 3: Run** `.venv/Scripts/python.exe -m pytest tests/test_truth.py -q` — FAIL (no module).
- [ ] **Step 4: Implement `job_finder/truth.py`.** `main` loads `settings.load()` and `settings.cv_text`, prepares
  the model (`llm.prepare(llm.model_name(s))`), reads each ad with the app's own `llm.evaluate(job,
  llm.render_rules(s))` (the two-argument call Task 4 makes the only one; answers saved to `truth/answers.json` after each ad, keyed by URL; `--saved` skips the
  model), judges with `grounding.verdict(answer, job, cv, s)`, releases the model in `finally`. It never writes the
  DB. Run against the installed app's data: `JOB_FINDER_DATA="$LOCALAPPDATA/Job Finder"`; the installed app is
  closed first (one model in 12 GB).
- [ ] **Step 5: Run** the tests — PASS; the whole suite — exit 0.
- [ ] **Step 6: Commit** `.gitignore`, `job_finder/truth.py`, `tests/test_truth.py`:
  "Truth check: the scoring measured against the author's labelled ads".

### Task 2: The quote checks

**Files:** Create `job_finder/quotes.py`; Test `tests/test_quotes.py`.

**Interfaces:**
- Produces: `norm(text: str) -> str`; `found(quote: str, text: str) -> bool`; `required(quote: str, text: str) ->
  bool`; `level(quote: str) -> str | None` ("A1".."C2", "NATIVE"); `language(text: str) -> str | None`
  (Czech, Slovak, English, German, Polish, Russian, Ukrainian, French, Spanish, Italian); `in_czech(text: str) ->
  bool`; `years(quote: str) -> int | None`; `RANKS = {"A1": 1, …, "C2": 6, "NATIVE": 7}`.

- [ ] **Step 1: Write the failing tests** (values from spec 27.2 and the prototype's real misses):

```python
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

def test_the_program_decides_what_is_required():
    assert quotes.required("Výbornou znalost českého jazyka", AD)
    assert quotes.required("Czech or Slovak language is required (at least level B2)", AD)  # "zvýhodněné" is another line
    assert not quotes.required("Knowledge of German is a plus (min. A2)", AD)
    assert not quotes.required("Znalost Python výhodou.", AD)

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
```
- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest tests/test_quotes.py -q` — FAIL (no module).
- [ ] **Step 3: Implement `job_finder/quotes.py`** from the prototype's `spike_rules` (`norm`, `quoted`/`_found`,
  `required`, `level_from_quote`, `language_name`, `YEARS`) with spec 27.2's word lists: `found` splits on "..." /
  "…" (parts of ≥ 3 characters), a part matches as a normalized substring or with `difflib` ratio ≥ 0.85 on the window
  around the longest match; `required` looks only inside the quote's own line, between `.;!?`, for whole-word
  WELCOMED words; `in_czech` = at least 10 of `ěřů` (any case); `years` = the first number before
  years/yrs/let/roky/roků/rok/rokov/roka.
- [ ] **Step 4: Run** the tests — PASS; whole suite — exit 0.
- [ ] **Step 5: Commit** "Quote checks: found in the ad, required, level, language, Czech text, years".

### Task 3: Skills matching without false ✓

**Files:** Modify `job_finder/grounding.py` (`cv_technologies`, `_phrase_in_cv`, `_skills`); Test
`tests/test_grounding.py`.

**Interfaces:**
- Produces: `grounding.cv_technologies(cv_text)` — technologies of the CV lines that are not "learning" lines
  (`LEARNING = r"\bin progress\b|not (?:yet )?(?:to be presented as )?done|currently learning|učím se"`);
  `_phrase_in_cv` skips learning lines and school lines (`SCHOOL = r"universit\w*|univerzit\w*|college|school|škol\w*|
  fakult\w*|faculty"`); `_skills` no longer drops a requirement whose dictionary technology the ad doesn't name.

- [ ] **Step 1: Write the failing tests:**

```python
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
```
  Update `test_skills_are_checked_against_the_ad_and_the_cv`: `Vue.js` (not in the ad) now stays as ✕ —
  `[("Python", "yes"), ("Vue.js", "no"), ("Django (has FastAPI)", "similar")]`; any other test that relied on a
  technology being dropped gets the ✕ in its expected marks (and its band, if the share changes).
- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest tests/test_grounding.py -q` — the three new tests FAIL.
- [ ] **Step 3: Implement** the three changes (`cv_technologies` keeps its `lru_cache`).
- [ ] **Step 4: Run** — PASS; whole suite — exit 0.
- [ ] **Step 5: Commit** "Skills: In progress lines and the school name give no skill; requirements of Czech ads stay".

### Task 4: The new questions and the author's three answers

**Files:** Modify `job_finder/llm.py`, `job_finder/grounding.py` (`verdict` rewritten; `facts`, `_degree`,
`_experience`, `_level`, `_language`, `_citizenship`, `_location`, `_area` removed), `job_finder/worker.py`
(`_evaluate`); `tests/helpers.py` (`model_answer`, `AD_TEXT`); Test `tests/test_llm.py`, `tests/test_grounding.py`,
`tests/test_worker.py`, `tests/test_window.py`.

**Interfaces:**
- Consumes: `quotes.*` (Task 2); `grounding.match`, `_skills`, `_title_skills`, `_foreign_languages`, `_title_rank`,
  `cv_technologies` (Task 3).
- Produces: `llm.NOT_IT = ["Teaching", "Consulting / finance", "Sales / marketing / customer service",
  "Other non-IT"]`, `llm.TYPES = [*AREAS, "Other IT", *NOT_IT]`, `llm.KINDS = ["experience", "seniority",
  "education", "workplace", "pay", "citizenship", "hours"]`, `llm.SCHEMA`, `llm.RULES` (spec 27.8, `{areas}` filled);
  `llm.ad_text(job: Job) -> str`; `llm.evaluate(job: Job, rules: str) -> dict`.
  `grounding.verdict(answer: dict, job: Job, cv_text: str, s: Settings) -> dict` with keys `verdict`, `score`,
  `reason`, `asks` (list of `{"kind", "text", "quote", "mark"}`, mark ∈ ok / warn / doubt / info), `must`, `nice`,
  `types`, `about`, `extraction` (the answer), and for older readers `summary` (= about), `have`, `missing`, `risks`.
  `tests/helpers.AD_TEXT = "Python. German B2."`; `model_answer(score)` for 10, 9, 8, 7, 6, 5, 2 — answers whose
  quotes are "Python" and "German B2" (jobs built in tests contain them).

- [ ] **Step 1: Write the failing tests for the model's questions** (`tests/test_llm.py`, replacing the 1.5 schema
  and facts tests):

```python
def test_the_model_quotes_before_it_concludes():
    props = llm.SCHEMA["properties"]
    assert list(props) == ["work", "languages", "conditions", "must_have", "nice_to_have"]
    assert list(props["work"]["properties"]) == ["about", "quote", "types"]
    assert list(props["languages"]["items"]["properties"]) == ["language", "quote", "level", "required"]
    assert props["work"]["properties"]["types"]["items"]["enum"] == [*settings.AREAS, "Other IT", *llm.NOT_IT]
    assert "copied exactly" in llm.RULES and "{areas}" not in llm.RULES
    assert all(f'"{area}"' in llm.RULES for area in settings.AREAS)

def test_evaluate_sends_the_ad_text_the_quotes_are_checked_against(monkeypatch):
    # the fake post and the 20 000-character job of test_evaluate_sends_only_the_truncated_ad, which this replaces
    llm.evaluate(job, "RULES-TEXT")
    body = sent["json"]
    assert body["max_tokens"] == 2000
    assert body["messages"][1]["content"] == llm.ad_text(job) == (
        "Title: Python Dev\nCompany: ACME\nLocation: Prague\nSource: Jobicy\n\n" + "x" * config.MAX_DESCRIPTION_CHARS)
```
- [ ] **Step 2: Write the failing verdict tests** (`tests/test_grounding.py`; the 1.4–1.6 condition tests go). The
  test answer `answer(**overrides)` = types ["Backend"], English "English B2", workplace "Hybrid, Prague office",
  must Python/SQL/Git, nice "Docker is a plus" — all quotes in `AD`; profile `S` as now (Czech B1, intern/junior,
  experience none, studying, Praha, remote):

```python
def test_your_kind_of_work_in_your_languages_is_apply():
    r = verdict(answer())
    assert (r["verdict"], r["score"], r["reason"]) == ("Apply", 9, "3 of 3 must-haves · 0 of 1 nice-to-haves")
    assert [(a["kind"], a["mark"]) for a in r["asks"]] == [("language", "ok"), ("workplace", "info")]

def test_the_score_follows_the_skills():
    assert verdict(answer(), cv=CV + "\nDocker")["score"] == 10  # share 1.0
    no_nice = answer(nice_to_have=[])
    assert [verdict(no_nice, cv=cv)["score"] for cv in ("Python and SQL", "Python only", "Waiter")] == [9, 8, 7]
    two = answer(must_have=[{"skill": "Python", "quote": "Python"}, {"skill": "SQL", "quote": "SQL"}], nice_to_have=[])
    assert verdict(two)["score"] == 8  # fewer than three must-haves: at most 8

def test_not_your_kind_of_work():
    for types in (["Teaching"], ["Data / analytics", "Consulting / finance"], ["Mobile"]):
        r = verdict(answer(work={**answer()["work"], "types": types}))
        assert (r["verdict"], r["score"]) == ("Not for you", 2)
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
    assert verdict(answer(), ad, s=replace(S, languages={"Czech": "B2"}))["verdict"] == "Apply"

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
    assert medior["verdict"] == "Apply" and ("seniority", "warn") in [(a["kind"], a["mark"]) for a in medior["asks"]]

def test_another_main_language_is_a_maybe():
    r = verdict(answer(must_have=[{"skill": "C#", "quote": "C#"}]), CSHARP_AD, cv=CPP_CV)
    assert (r["verdict"], r["reason"]) == ("Maybe", "Main language C#/.NET isn't in your CV")

def test_a_quote_the_ad_doesnt_have_counts_for_nothing():
    plain = replace(AD, title="Junior Developer")  # no technology in the title to become a must-have
    r = verdict(answer(languages=[{"language": "German", "quote": "German C1", "level": "C1", "required": True}],
                       must_have=[{"skill": "Kubernetes", "quote": "Kubernetes"}]), plain)
    assert r["verdict"] == "Apply" and r["must"] == []
    assert r["reason"] == "The ad names no concrete requirements: read it before applying"

def test_other_conditions_are_warnings_with_quotes():
    ad = with_text("Státní občanství ČR. Unpaid internship. Office in Bratislava. Bachelor's degree. Full-time.")
    conditions = [{"kind": "citizenship", "quote": "Státní občanství ČR"}, {"kind": "pay", "quote": "Unpaid internship"},
                  {"kind": "workplace", "quote": "Office in Bratislava"}, {"kind": "education", "quote": "Bachelor's degree"},
                  {"kind": "hours", "quote": "Full-time"}]
    r = verdict(answer(conditions=conditions), ad)
    assert r["verdict"] == "Apply" and r["reason"].endswith(" · ⚠ Requires Czech citizenship")
    assert [(a["kind"], a["mark"]) for a in r["asks"]][1:] == [
        ("citizenship", "warn"), ("pay", "warn"), ("workplace", "warn"), ("education", "warn"), ("hours", "info")]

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
```
- [ ] **Step 3: Run** `.venv/Scripts/python.exe -m pytest tests/test_llm.py tests/test_grounding.py -q` — FAIL.
- [ ] **Step 4: Implement `llm`:** `SCHEMA` and `RULES` from spec 27.1/27.8 (field order as tested), `ad_text`,
  `evaluate(job, rules)` posting `ad_text(job)`; the evaluation key changes by itself (the rules text changed).
- [ ] **Step 5: Implement `grounding.verdict`** per spec 27.2–27.3, first matching answer wins:
  Not for you (any `NOT_IT` type, or no type in the profile's areas; Full-stack ↔ Backend/Frontend; "Other IT"
  passes) → Maybe doubts in this order: languages (verified quote, `quotes.required`, level from `quotes.level`;
  missing in the profile or ≥ 2 ranks above, Czech/Slovak twins), the Czech ad without Czech/Slovak (profile Czech
  below B2), years ≥ `EXPERIENCE_YEARS[s.experience] + 2.5`, a level ≥ 2 above the profile's highest (title via
  `_title_rank`, else a seniority quote), `_foreign_languages` → else Apply. Asks: one row per verified language
  (ok / warn one rank above / doubt) and condition (experience: doubt or warn; seniority: doubt / warn one step /
  info; education: warn when it names a degree and the profile has none or is studying; workplace: info when it names
  the profile's city or its junior.guru form, or a remote word while `s.remote`, else warn; pay: warn on
  unpaid / neplacen; citizenship: warn unless the sentence is about not discriminating (`NOT_A_REQUIREMENT`); hours:
  info), plus the implicit-Czech row. Row texts: a language — "Czech C1" ("· you: B1" added when warn or doubt;
  "Czech, level not stated" for the implicit row); a doubt or warning the program computed (years, seniority) — its
  reason ("Requires 3+ years · you: none", "Medior role · you: intern, junior"); any other condition — "" (the card
  shows its quote). Reasons as in the tests; Apply's reason = the count line ("The ad names no
  concrete requirements: read it before applying" without must-haves) + " · ⚠ Requires X citizenship" when one is
  warned. Requirements: quote verified, then `_skills` + `_title_skills` as now. Scores per Global Constraints.
- [ ] **Step 6: Rewrite `tests/helpers.model_answer`** (shapes: 10 = must ✓✓✓; 9 = ✓✓✕; 8 = ✓✕✕; 7 = ✕✕✕;
  6 = ✓✓✓ + German "German B2"; 5 = ✕✕✕ + German; 2 = types ["Teaching"]) and `AD_TEXT`; in `tests/test_worker.py`
  give the fixture's and the old-jobs test's jobs `description=AD_TEXT` and turn `model_answer(3)` into
  `model_answer(2)`; `worker._evaluate` calls `llm.evaluate(job, rules)`.
- [ ] **Step 7: Update the window tests that use old verdicts:** `verdict_row`'s default description becomes
  `AD_TEXT`; `test_a_new_cv_gives_new_verdicts_without_scoring_again` asserts the score falls from 10 to 7 (the job
  stays: skills no longer decide the band); `test_saving_the_profile_recounts_the_verdicts` uses `model_answer(6)`
  (German) and asserts 6 → 10 after saving German B2 in the profile, without the model; delete the three card tests
  of the old conditions (`…shows_the_verdict_band_conditions_and_skills`, `…warns_about_a_required_citizenship`,
  `…says_why_a_job_is_out_of_reach`) — Task 5 writes their successors.
- [ ] **Step 8: Run** the whole suite — exit 0.
- [ ] **Step 9: Commit** "Scoring: the model quotes the ad, the program gives the author's three answers".

### Task 5: The card shows what the ad asks

**Files:** Modify `job_finder/window.py` (`_build_verdict`, `_fill_verdict`), `job_finder/style.py`
(`VERDICT_COLORS`), possibly `grounding` constants; Test `tests/test_window.py`.

**Interfaces:**
- Consumes: the verdict dict of Task 4 (`verdict`, `score`, `reason`, `asks`, `must`, `nice`, `about`).
- Produces: `window.v_conditions_caption` (caption label: "WHAT THE AD ASKS" for new verdicts, "CONDITIONS" for
  1.4–1.6 ones); `window.v_conditions` rows (mark, name, detail) for both formats.

- [ ] **Step 1: Write the failing tests:**

```python
def test_card_shows_the_verdict_and_what_the_ad_asks(window):
    facts = {**model_answer(10), "conditions": [{"kind": "citizenship", "quote": "Státní občanství ČR"}]}
    verdict_row("c", facts, description=AD_TEXT + " Státní občanství ČR.")
    window.load_rows(); window.table.selectRow(0)
    assert window.v_title.text() == "APPLY · 10/10"
    assert window.v_reason.text() == "3 of 3 must-haves · ⚠ Requires Czech citizenship"
    assert window.v_conditions_caption.text() == "WHAT THE AD ASKS"
    mark, name, detail = window.v_conditions[0]
    assert (mark.text(), name.text(), detail.text()) == ("⚠", "Citizenship", "«Státní občanství ČR»")
    assert style.MATCH_COLORS["similar"] in mark.styleSheet()

def test_card_says_why_a_job_is_a_maybe(window):
    verdict_row("g", model_answer(6))
    window.load_rows(); window.table.selectRow(0)
    assert (window.v_title.text(), window.v_reason.text()) == (
        "MAYBE · 6/10", "Requires German B2 · you: none — «German B2»")
    assert [m.text() for m, _, _ in window.v_conditions] == ["✕"]

def test_older_verdicts_keep_their_conditions(window):
    old = {"verdict": "Strong fit", "score": 8, "reason": "3 of 3 must-haves · all conditions met", "must": [],
           "nice": [], "about": "A job.", "conditions": [
               {"name": "Degree", "ok": True, "detail": "Not asked", "reason": ""},
               {"name": "Experience", "ok": True, "detail": "Not asked", "reason": ""}]}  # as 1.6 saved it
    s = use_settings(config.CV_PATH)
    job = Job(url="o", source="src-o", title="Junior Backend Developer", company="ACME", city="Prague",
              published=date.today().isoformat(), description=AD_TEXT)
    db.save_jobs(job.source, [job]); db.save_evaluation("o", old, worker.read_cv(s)[1]); db.mark_all_seen()
    window.load_rows(); window.table.selectRow(0)
    assert window.v_title.text() == "STRONG FIT · 8/10"
    assert window.v_conditions_caption.text() == "CONDITIONS"
    assert [(m.text(), n.text()) for m, n, _ in window.v_conditions][:2] == [("✓", "Degree"), ("✓", "Experience")]
```
- [ ] **Step 2: Run** `.venv/Scripts/python.exe -m pytest tests/test_window.py -q -k "card or older_verdicts"` — FAIL.
- [ ] **Step 3: Implement:** marks ✓ ok / ⚠ warn / ✕ doubt / · info in `MATCH_COLORS` yes / similar / no / muted;
  name = kind title-cased (Language, Experience, Level for seniority, Education, Workplace, Pay, Citizenship,
  Hours); detail = `text` and «quote» (only the quote when text is empty); old evaluations keep today's rendering;
  `VERDICT_COLORS` gets Apply = Strong fit's green, Maybe = Stretch's amber, Not for you = Other area's grey (old
  names stay for old cards).
- [ ] **Step 4: Run** — PASS; whole suite — exit 0.
- [ ] **Step 5: The author picks the wording.** Render the real `MainWindow` card (offscreen, `QT_QPA_FONTDIR=
  C:/Windows/Fonts`, real DB copy, `Worker.start` patched out, process events several times before `grab()`) for an
  Apply, a Maybe and a Not for you in 2–3 naming variants (e.g. Apply / Maybe / Not for you; Good fit / Check first /
  Not for you); look at the PNGs, send them; set the constants and the tests' strings to his choice.
- [ ] **Step 6: Run** the whole suite — exit 0. **Commit** "Card: what the ad asks, with quotes; the author's
  verdict names".

### Task 6: Measured, then released as 1.7.0

**Files:** Modify `job_finder/config.py` (`VERSION = "1.7.0"`), `README.md`, `docs/how-it-works.ru.md`;
`truth/` (fresh set, answers).

**Interfaces:**
- Consumes: `python -m job_finder.truth` (Task 1), the whole new chain (Tasks 2–5).

- [ ] **Step 1: The 30.** Close the installed app (tray Quit), check `nvidia-smi` for a game, run
  `JOB_FINDER_DATA="$LOCALAPPDATA/Job Finder" .venv/Scripts/python.exe -m job_finder.truth truth/ads.json`
  (~12 min, background). Expected: `N of 30 match the author` with N ≥ 22. Below 22: stop and go through the misses
  with the author (spec 27.6) — no rules fitted to single ads.
- [ ] **Step 2: A fresh set.** Pick 20 active ads not among the 30 (last 14 days, mixed sources and current scores),
  read each and write their facts with quotes (`truth/page/jobs_data2.py`, the same format; `build.py` checks every
  quote), publish the page as a new artifact with collection "labels", ask the author to label; save
  `truth/ads2.json`; run the check on it. Expected ≥ 14 of 20 (70 %); below — as in Step 1.
- [ ] **Step 3: The whole list.** On a copy of the installed DB, score the 100 newest active jobs with the new chain
  (background, ~40 min); print how many fall into each answer before (old scores, 7+/5–6/<5) and after, and 10
  random titles per answer; look for anything absurd and show the author.
- [ ] **Step 4: Docs and version.** `config.VERSION = "1.7.0"`; README (what's new: three answers with quotes, how
  long the first re-score takes) and `docs/how-it-works.ru.md` (the new scheme in plain words); whole suite — exit 0.
- [ ] **Step 5: Build** `powershell -ExecutionPolicy Bypass -File build.ps1` — `dist/JobFinder-Setup.exe` exists.
- [ ] **Step 6: Commit** "Version 1.7.0: the scoring the author's way; docs". Merge into `main` only on the
  author's word; the GitHub release (tag v1.7.0, asset JobFinder-Setup.exe) is published by the author.

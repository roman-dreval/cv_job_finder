import os
from pathlib import Path
from dataclasses import replace
from datetime import date, timedelta

import pytest
from helpers import AD_TEXT, model_answer, use_settings

from job_finder import config, db, grounding, llm, lmstudio, settings, sources, worker
from job_finder.sources import Job


def days_ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def job(url, title="Junior Python dev", source="Jobicy", published=None, description=AD_TEXT):
    return Job(url=url, source=source, title=title, company="A", city="",
               published=days_ago(1) if published is None else published, description=description)


def keys():
    return worker.list_keys(worker.read_cv(settings.load())[1])


def listed():
    """The jobs of the list by url: the ones the model read and the ones the program only sorted."""
    return {row["url"]: row["evaluation"] for row in db.list_jobs(keys(), 1)}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "jobs.db")
    cv = tmp_path / "master_cv.md"
    db.init()
    use_settings(cv)
    # The user's level in the title: the jobs are listed and the model reads them. u3 is the newest
    jobs = [job(f"u{i}", f"Junior Python dev {i}", published=days_ago(4 - i)) for i in (1, 2, 3)]
    monkeypatch.setattr(sources, "fetch_all", lambda s: ({"Jobicy": jobs}, {}))
    monkeypatch.setattr(llm, "prepare", lambda model: None)
    monkeypatch.setattr(lmstudio, "everything_ready", lambda model: True)
    # Not the real "Windows is busy" check: a full-screen app open while the tests run would pause the reading
    monkeypatch.setattr(worker.Worker, "pause_check", staticmethod(lambda: False))
    released = []
    monkeypatch.setattr(llm, "release", lambda wait=True: released.append(wait))
    return released


def fetch(monkeypatch, *jobs):
    monkeypatch.setattr(sources, "fetch_all", lambda s: ({"Jobicy": list(jobs)}, {}))


def test_model_lost_stops_the_reading(setup, monkeypatch):
    calls = []

    def lost(job, rules):
        calls.append(job.url)
        raise llm.ModelLost("got an answer from qwen/qwen3.8-27b")

    monkeypatch.setattr(llm, "evaluate", lost)

    message = worker.Worker()._refresh()

    assert calls == ["u3"]  # stopped after the very first ad
    assert "qwen/qwen3.8-27b" in message
    assert setup == [True]
    assert len(db.pending_jobs(keys()[0])) == 3  # another model's answers are not saved
    assert [evaluation["read"] for evaluation in listed().values()] == [False] * 3  # the list is there all the same


def test_summary_counts_the_list_and_what_the_ai_read(setup, monkeypatch):
    read = []
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: read.append(job.url) or model_answer())

    assert worker.Worker()._refresh() == "Done: 3 jobs in your list, the AI has read 3"
    assert read == ["u3", "u2", "u1"]  # the same group and tags: the newest first
    fetch(monkeypatch, job("only"))
    assert worker.Worker()._refresh() == "Done: 1 job in your list, the AI has read 1"


def test_incomplete_settings_stop_the_refresh(setup, monkeypatch):
    settings.save(replace(settings.load(), languages={}))  # e.g. saved by an older version of the app
    monkeypatch.setattr(sources, "fetch_all", lambda s: pytest.fail("nothing is fetched without complete settings"))
    assert worker.Worker()._refresh() == "Finish the setup in Settings first"


def test_unreadable_cv_stops_before_the_reading(setup, monkeypatch):
    s = settings.load()
    settings.save(replace(s, cv_path=s.cv_path + ".missing"))
    monkeypatch.setattr(llm, "evaluate", lambda *a: pytest.fail("must not read"))
    assert worker.Worker()._refresh().startswith("Can't read your CV")


def test_key_changes_with_the_model_and_rules_only(setup):
    s = settings.load()
    text, key = worker.read_cv(s)
    assert text == "Python developer" and key == worker.scoring_key(s)
    # The model reads only the ad: the profile and the CV are compared by the program again in an instant
    assert worker.read_cv(replace(s, city="Brno", levels=["mid"], education="master", areas=["Frontend"]))[1] == key
    assert worker.read_cv(replace(s, main_skill="Go", skills=["Go"]))[1] == key
    Path(s.cv_path).write_text("Senior SQL developer", encoding="utf-8")  # temporary CV from the fixture
    assert worker.read_cv(s)[1] == key
    assert worker.scoring_key(replace(s, model="google/gemma-4-e4b")) != key
    assert worker.read_cv(None) is None
    assert worker.list_keys(key) == (key, key + worker.UNREAD)


def test_the_list_is_there_at_once_and_the_model_reads_only_what_it_shows(setup, monkeypatch):
    fetch(monkeypatch, job("mine", "Junior Python dev", published=days_ago(9)),
          job("plain", "Python dev", source="junior.guru"),  # no level, a board for beginners: listed
          job("senior", "Senior Python dev"), job("general", "Python dev"),  # another level: behind Other levels
          job("no-tag", "Junior Java dev", description="Java."))
    monkeypatch.setattr(sources, "dedupe", lambda fetched: fetched)
    read, urls = [], []
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: read.append(job.url) or model_answer())
    w = worker.Worker()
    w.listed.connect(urls.extend)
    assert w._refresh() == "Done: 2 jobs in your list, the AI has read 2"
    assert read == ["mine", "plain"]  # the user's level first, though the other job is newer
    assert sorted(urls) == ["general", "mine", "plain", "senior"]  # every job with a tag gets its place
    groups = {url: (evaluation["group"], evaluation["read"]) for url, evaluation in listed().items()}
    assert groups == {"mine": ("mine", True), "plain": ("unknown", True), "senior": ("other", False),
                      "general": ("other", False)}
    assert db.pending_jobs(keys()) == []  # the job without a tag is sorted too: nothing to look at again

    urls.clear()
    monkeypatch.setattr(llm, "evaluate", lambda *args: pytest.fail("nothing new to read"))
    monkeypatch.setattr(grounding, "verdict", lambda *args: pytest.fail("nothing new to sort"))
    assert w._refresh() == "Done: 2 jobs in your list, the AI has read 2" and urls == []


def test_read_rows_carry_first_seen(setup, monkeypatch):
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: model_answer())
    w = worker.Worker()
    rows = []
    w.evaluated.connect(rows.append)
    w._refresh()
    assert len(rows) == 3 and all(r["first_seen"] and r["evaluation"]["read"] and r["rank"] == 2 for r in rows)


def test_remote_sources_not_fetched_are_saved_as_such(setup, monkeypatch):
    settings.save(replace(settings.load(), remote=False))
    monkeypatch.setattr(sources, "fetch_all", lambda s: ({"Jobicy": [], "junior.guru": []}, {}))
    saved = []
    monkeypatch.setattr(db, "save_jobs", lambda name, jobs, **kwargs: saved.append((name, kwargs.get("fetched", True))))
    worker.Worker()._refresh()
    assert dict(saved) == {"Jobicy": False, "junior.guru": True}  # Jobicy is remote-only: not asked, not gone


def test_old_jobs_are_listed_but_not_read(setup, monkeypatch):
    # Older than the widest freshness filter (30 days): the model's time is not spent on them
    fetch(monkeypatch, job("old", published=days_ago(31)), job("month", published=days_ago(30)),
          job("undated", published=""))
    monkeypatch.setattr(sources, "dedupe", lambda fetched: fetched)
    read = []
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: read.append(job.url) or model_answer())
    worker.Worker()._refresh()
    assert sorted(read) == ["month", "undated"]
    assert {url: evaluation["read"] for url, evaluation in listed().items()} == {
        "old": False, "month": True, "undated": True}


def test_reading_pauses_while_windows_is_busy(setup, monkeypatch):
    answers = iter([False, True])  # a full-screen game starts after the first ad
    monkeypatch.setattr(worker.Worker, "pause_check", staticmethod(lambda: next(answers)))
    read = []
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: read.append(job.url) or model_answer())
    w = worker.Worker()
    message = w._refresh()
    assert len(read) == 1 and w.paused and message.startswith("Paused")
    assert setup == [True]  # the model is unloaded, the game gets the graphics card


def test_without_the_model_the_list_is_there_and_nothing_is_loaded(setup, monkeypatch):
    monkeypatch.setattr(lmstudio, "everything_ready", lambda model: False)
    monkeypatch.setattr(lmstudio, "lms_installed", lambda: True)
    monkeypatch.setattr(llm, "prepare", lambda model: pytest.fail("no model: nothing to load"))
    w = worker.Worker()
    assert w._refresh() == "The AI model isn't downloaded yet: click Get AI model"
    assert w.model_missing
    assert {url: (e["verdict"], e["tags"], e["read"]) for url, e in listed().items()} == {
        url: ("Your level", ["Python"], False) for url in ("u1", "u2", "u3")}
    monkeypatch.setattr(lmstudio, "downloading", True)
    assert w._refresh() == "Downloading the AI model: the ads will be read when it has finished"
    monkeypatch.setattr(lmstudio, "downloading", False)
    monkeypatch.setattr(lmstudio, "lms_installed", lambda: False)
    assert w._refresh() == "LM Studio isn't installed: click Get AI model"
    monkeypatch.setattr(lmstudio, "everything_ready", lambda model: True)
    monkeypatch.setattr(llm, "prepare", lambda model: None)
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: model_answer())
    assert w._refresh() == "Done: 3 jobs in your list, the AI has read 3"
    assert not w.model_missing


def test_reading_goes_on_with_the_copy_when_the_cv_file_is_gone(setup, monkeypatch):
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: model_answer())
    worker.Worker()._refresh()  # the copy is made
    key = worker.read_cv(settings.load())[1]
    Path(settings.load().cv_path).unlink()
    monkeypatch.setattr(llm, "evaluate", lambda *args: pytest.fail("nothing new to read"))
    message = worker.Worker()._refresh()
    assert "the saved copy is used" in message
    assert worker.read_cv(settings.load())[1] == key  # same key: nothing is read again


def test_a_big_reading_waits_unless_asked_and_the_list_doesnt(setup, monkeypatch):
    monkeypatch.setattr(config, "BIG_PASS_JOBS", 2)
    monkeypatch.setattr(llm, "evaluate", lambda *args: pytest.fail("a big pass waits for the user"))
    w = worker.Worker()
    assert w._refresh() == "3 ads for the AI to read (about 1 min): click Read the ads"
    assert w.waiting == 3 and len(listed()) == 3
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: model_answer())
    w.manual = True  # the button, the setup's Start search, or Save in Settings
    assert w._refresh() == "Done: 3 jobs in your list, the AI has read 3" and w.waiting == 0


def test_cancel_stops_after_the_current_ad(setup, monkeypatch):
    w = worker.Worker()
    calls = []

    def evaluate(job, rules):
        calls.append(job.url)
        w.cancel()  # Save in Settings while this ad is read
        return model_answer()

    monkeypatch.setattr(llm, "evaluate", evaluate)
    assert w._refresh().startswith("Stopped: the settings changed")
    assert len(calls) == 1 and setup == [True]  # the model is released


def test_an_edited_cv_file_only_recounts(setup, monkeypatch):
    calls = []

    def evaluate(job, rules):
        calls.append(job.url)
        if len(calls) == 1:
            cv = Path(settings.load().cv_path)
            stat = cv.stat()
            cv.write_text("Senior SQL analyst", encoding="utf-8")  # saved in its own program during the pass
            os.utime(cv, ns=(stat.st_mtime_ns + 10**9, stat.st_mtime_ns + 10**9))
        return model_answer()

    monkeypatch.setattr(llm, "evaluate", evaluate)
    assert worker.Worker()._refresh() == "Done: 3 jobs in your list, the AI has read 3"  # the model read the ads
    assert len(calls) == 3
    monkeypatch.setattr(llm, "evaluate", lambda *args: pytest.fail("a new CV doesn't need the model"))
    message = worker.Worker()._refresh()  # the next pass copies the CV and counts the cards again
    assert settings.CV_CHANGED in message and message.startswith("Done: 3 jobs in your list, the AI has read 3")
    # This CV has no Python: the jobs stay in their place, the requirement is no longer met
    assert {(e["read"], e["score"], e["must"][0]["match"]) for e in listed().values()} == {(True, 1, "no")}


def test_the_reading_never_overwrites_settings_saved_meanwhile(setup):
    stale = settings.load()  # what the pass read at its start
    settings.save(replace(stale, city="Brno"))  # Save in Settings during the pass
    settings.sync_cv(stale)
    assert settings.load().city == "Brno" and settings.load().cv_stamp


def test_recount_gives_new_cards_without_the_model(setup, monkeypatch):
    fetch(monkeypatch, job("read"), job("old", published=days_ago(40)))  # the old one stays unread
    monkeypatch.setattr(sources, "dedupe", lambda fetched: fetched)
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: model_answer(german=True))
    worker.Worker()._refresh()
    s = settings.load()
    monkeypatch.setattr(llm, "evaluate", lambda *args: pytest.fail("Settings don't need the model"))
    assert {url: (e["verdict"], e["read"], e["marks"]) for url, e in listed().items()} == {
        "read": ("Your level", True, ["German B2"]), "old": ("Your level", False, [])}
    settings.save(replace(s, levels=["senior"], languages={"English": "B2", "German": "B2"}))
    assert worker.recount(settings.load()) == 2
    # A junior job is another level for a senior, and German is in the profile now; what the model read is kept
    assert {url: (e["verdict"], e["read"], e["marks"]) for url, e in listed().items()} == {
        "read": ("Another level", True, []), "old": ("Another level", False, [])}
    assert [j.url for j, _ in db.unread_jobs(keys()[1])] == ["old"]  # an unread job stays unread
    settings.save(s)
    worker.recount(settings.load())
    assert listed()["read"]["marks"] == ["German B2"] and listed()["read"]["verdict"] == "Your level"


def test_a_pass_after_new_settings_counts_the_cards_first(setup, monkeypatch):
    monkeypatch.setattr(llm, "evaluate", lambda job, rules: model_answer(german=True))
    w = worker.Worker()
    w._refresh()
    assert {tuple(e["marks"]) for e in listed().values()} == {("German B2",)}
    settings.save(replace(settings.load(), languages={"English": "B2", "German": "B2"}))  # Save in Settings
    monkeypatch.setattr(sources, "fetch_all", lambda s: pytest.fail("the same search: nothing to download"))
    monkeypatch.setattr(llm, "evaluate", lambda *args: pytest.fail("the profile doesn't need the model"))
    statuses, reloads = [], []
    w.status.connect(statuses.append)
    w.listed.connect(reloads.append)
    w.recount_first = w.skip_fetch = True  # what the window asks for
    assert w._refresh() == "Done: 3 jobs in your list, the AI has read 3"
    assert statuses[0] == "Applying the new settings…" and reloads == [[]]  # the window re-reads the list
    assert {tuple(e["marks"]) for e in listed().values()} == {()}
    assert (w.recount_first, w.skip_fetch) == (False, False)  # for one pass only


def test_recount_leaves_older_scores_alone(setup):
    s = settings.load()
    key = worker.read_cv(s)[1]
    db.save_jobs("Jobicy", [job("u1")])
    db.save_evaluation("u1", {"score": 7, "summary": "", "have": [], "missing": [], "risks": []}, key)  # 1.1
    assert worker.recount(s) == 0
    assert db.list_jobs(key, 1)[0]["score"] == 7

import os
from pathlib import Path
from dataclasses import replace
from datetime import date, timedelta

import pytest
from helpers import AD_TEXT, use_settings

from job_finder import config, db, grounding, settings, sources, worker
from job_finder.sources import Job


def days_ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def job(url, title="Junior Python dev", source="Jobicy", published=None, description=AD_TEXT):
    return Job(url=url, source=source, title=title, company="A", city="",
               published=days_ago(1) if published is None else published, description=description)


def listed():
    """The jobs of the list by url, with their cards."""
    return {row["url"]: row["evaluation"] for row in db.list_jobs(worker.scoring_key(), 1)}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "jobs.db")
    db.init()
    use_settings(tmp_path / "master_cv.md", skills=["Python", "SQL", "Docker"], levels=["intern", "junior"])
    fetch(monkeypatch, job("mine", "Junior Python dev"), job("senior", "Senior Python dev"),
          job("java", "Junior Java dev", description="Java and SQL."), job("plain", "Python dev"))


def fetch(monkeypatch, *jobs):
    monkeypatch.setattr(sources, "fetch_all", lambda s: ({"Jobicy": list(jobs)}, {}))
    monkeypatch.setattr(sources, "dedupe", lambda fetched: fetched)


def test_a_pass_puts_the_users_jobs_into_the_list_at_once(setup, monkeypatch):
    urls = []
    w = worker.Worker()
    w.listed.connect(urls.extend)
    assert w._refresh() == "Done: 1 job for you"
    assert urls == ["mine"]  # the main skill and the user's level
    assert listed() == {"mine": {"score": 2, "tags": ["Python", "SQL"], "level": "Junior: named in the title",
                                 "badge": "Junior"}}
    # The other jobs have their card too, so they aren't looked at again
    assert db.pending_jobs(worker.scoring_key()) == []
    monkeypatch.setattr(grounding, "card", lambda *args: pytest.fail("nothing new to sort"))
    urls.clear()
    assert w._refresh() == "Done: 1 job for you" and urls == []


def test_the_summary_counts_the_list(setup, monkeypatch):
    fetch(monkeypatch, job("a"), job("b", "Python Intern"), job("c", "Graduate Python Engineer"))
    assert worker.Worker()._refresh() == "Done: 3 jobs for you"
    fetch(monkeypatch)
    assert worker.Worker()._refresh() == "Done: 0 jobs for you"  # Jobicy returns its whole list: the jobs are gone


def test_incomplete_settings_stop_the_refresh(setup, monkeypatch):
    settings.save(replace(settings.load(), skills=[]))  # e.g. saved by an older version of the app
    monkeypatch.setattr(sources, "fetch_all", lambda s: pytest.fail("nothing is fetched without complete settings"))
    assert worker.Worker()._refresh() == "Finish the setup in Settings first"


def test_the_key_is_the_apps_version(setup, monkeypatch):
    s = settings.load()
    text, key = worker.read_cv(s)
    assert text == "Python developer" and key == worker.scoring_key() == f"cards {config.VERSION}"
    assert worker.read_cv(None) is None
    worker.Worker()._refresh()
    monkeypatch.setattr(config, "VERSION", "99.0.0")  # a new version may have new rules for the list
    assert len(db.pending_jobs(worker.scoring_key())) == 4  # every card is counted again
    assert worker.Worker()._refresh() == "Done: 1 job for you"


def test_remote_sources_not_fetched_are_saved_as_such(setup, monkeypatch):
    settings.save(replace(settings.load(), remote=False))
    monkeypatch.setattr(sources, "fetch_all", lambda s: ({"Jobicy": [], "junior.guru": []}, {}))
    saved = []
    monkeypatch.setattr(db, "save_jobs", lambda name, jobs, **kwargs: saved.append((name, kwargs.get("fetched", True))))
    worker.Worker()._refresh()
    assert dict(saved) == {"Jobicy": False, "junior.guru": True}  # Jobicy is remote-only: not asked, not gone


def test_the_list_needs_no_readable_cv(setup, monkeypatch):
    s = settings.load()
    settings.save(replace(s, cv_path=s.cv_path + ".missing"))  # the file is gone and there is no copy yet
    message = worker.Worker()._refresh()
    assert message.startswith("Done: 1 job for you; can't read your CV (file not found")


def test_an_edited_cv_file_is_copied_again(setup):
    worker.Worker()._refresh()  # the copy is made
    cv = Path(settings.load().cv_path)
    stat = cv.stat()
    cv.write_text("Senior SQL analyst", encoding="utf-8")
    os.utime(cv, ns=(stat.st_mtime_ns + 10**9, stat.st_mtime_ns + 10**9))
    assert worker.Worker()._refresh() == f"Done: 1 job for you; {settings.CV_CHANGED}"
    assert settings.saved_copy() == "Senior SQL analyst"


def test_cancel_stops_after_the_download(setup, monkeypatch):
    w = worker.Worker()
    monkeypatch.setattr(grounding, "card", lambda *args: pytest.fail("a cancelled pass sorts nothing"))
    w.cancel()  # Save in Settings during the download
    assert w._refresh() == "Stopped: the settings changed, starting again"


def test_the_reading_never_overwrites_settings_saved_meanwhile(setup):
    stale = settings.load()  # what the pass read at its start
    settings.save(replace(stale, city="Brno"))  # Save in Settings during the pass
    settings.sync_cv(stale)
    assert settings.load().city == "Brno" and settings.load().cv_stamp


def test_recount_follows_new_levels_and_skills(setup):
    worker.Worker()._refresh()
    s = settings.load()
    settings.save(replace(s, levels=["senior"], skills=["Python", "Docker"]))
    assert worker.recount(settings.load()) == 4
    assert listed() == {"senior": {"score": 1, "tags": ["Python"], "level": "Senior: named in the title",
                                   "badge": "Senior"}}


def test_a_pass_after_new_settings_counts_the_cards_first(setup, monkeypatch):
    w = worker.Worker()
    w._refresh()
    settings.save(replace(settings.load(), levels=["senior"]))  # Save in Settings
    monkeypatch.setattr(sources, "fetch_all", lambda s: pytest.fail("the same search: nothing to download"))
    statuses, reloads = [], []
    w.status.connect(statuses.append)
    w.listed.connect(reloads.append)
    w.recount_first = w.skip_fetch = True  # what the window asks for
    assert w._refresh() == "Done: 1 job for you"
    assert statuses[0] == "Applying the new settings…" and reloads == [[]]  # the window re-reads the list
    assert set(listed()) == {"senior"}
    assert (w.recount_first, w.skip_fetch) == (False, False)  # for one pass only


def test_recount_leaves_older_scores_alone(setup):
    db.save_jobs("Jobicy", [job("u1")])
    db.save_evaluation("u1", {"score": 7, "summary": "", "have": [], "missing": [], "risks": []}, "an older key")
    assert worker.recount(settings.load()) == 0

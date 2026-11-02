import io
import json
import sys

from job_finder import settings, truth

JOB = {"url": "a", "source": "Jobicy", "title": "Junior Python Developer", "company": "ACME", "city": "Prague",
       "published": "2026-11-01", "description": "Python, SQL, Git.", "salary": ""}


def test_scores_map_to_the_authors_answers():
    # The author's three answers (spec 27.3): Apply 7–10, Maybe 5–6, Not for you below
    assert [truth.answer(s) for s in (10, 7, 6, 5, 4, 2)] == ["yes", "yes", "maybe", "maybe", "no", "no"]


def test_the_check_counts_agreement(tmp_path):
    path = tmp_path / "ads.json"
    path.write_text(json.dumps([{**JOB, "url": u, "label": l} for u, l in (("a", "yes"), ("b", "no"))]), "utf-8")
    ads = truth.load(path)
    assert [(ad.job.url, ad.label) for ad in ads] == [("a", "yes"), ("b", "no")]
    read = []
    report = truth.check(ads, read=lambda job: read.append(job.url) or {"url": job.url},
                         judge=lambda answer, job: {"score": 8, "reason": f"r-{answer['url']}"})
    assert read == ["a", "b"]  # every ad is read once, in order
    assert (report["matched"], report["total"]) == (1, 2)
    assert report["misses"] == [(JOB["title"], "no", "yes", "r-b")]


def test_the_report_prints_on_a_windows_console(tmp_path, monkeypatch):
    # Czech titles and "·" on a console in cp1251 (the author's Windows) stopped the report with UnicodeEncodeError
    ads, answers = tmp_path / "ads.json", tmp_path / "answers.json"
    ads.write_text(json.dumps([{**JOB, "title": "Integrační vývojář", "label": "no"}]), "utf-8")
    answers.write_text(json.dumps({"a": {}}), "utf-8")
    monkeypatch.setattr(settings, "load", lambda: settings.Settings())
    monkeypatch.setattr(settings, "cv_text", lambda s: "Python developer")
    monkeypatch.setattr(truth.grounding, "verdict", lambda answer, job, cv, s: {"score": 9, "reason": "3 of 3 · ✓"})
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1251")
    monkeypatch.setattr(sys, "stdout", console)
    assert truth.main([str(ads), "--saved", str(answers)]) == 0
    console.flush()
    assert "0 of 1 match the author" in console.buffer.getvalue().decode("cp1251")

import io
import json
import sys

from job_finder import settings, truth

JOB = {"url": "a", "source": "Jobicy", "title": "Junior Python Developer", "company": "ACME", "city": "Prague",
       "published": "2026-11-01", "description": "Python, SQL, Git.", "salary": ""}


def labelled(tmp_path, *ads):
    path = tmp_path / "ads.json"
    path.write_text(json.dumps([{**JOB, "url": url, "title": title, "label": label} for url, title, label in ads]),
                    "utf-8")
    return path


def test_the_agreement_counts_pairs_the_list_orders_like_the_author(tmp_path):
    ads = truth.load(labelled(tmp_path, ("a", "A", "yes"), ("b", "B", "maybe"), ("c", "C", "no"), ("d", "D", "no")))
    assert [(ad.job.url, ad.label) for ad in ads] == [("a", "yes"), ("b", "maybe"), ("c", "no"), ("d", "no")]
    places = {"a": (2, 5), "b": (1, 9), "c": (1, 3), "d": (2, 0)}
    # Pairs with different answers: a-b, a-c, a-d, b-c, b-d; the list puts d (his "no") above b: 4 of 5
    assert truth.agreement(ads, lambda job: places[job.url]) == 0.8
    assert truth.agreement(ads, lambda job: (0, 0)) == 0.5  # every job in the same place: a coin
    assert truth.agreement(ads[2:], lambda job: places[job.url]) == 0.0  # no pair to compare


def test_the_report_prints_on_a_windows_console(tmp_path, monkeypatch):
    # Czech titles and "·" on a console in cp1251 (the author's Windows) stopped the report with UnicodeEncodeError
    ads = labelled(tmp_path, ("a", "Junior Python Developer", "yes"), ("b", "Integrační vývojář", "no"))
    monkeypatch.setattr(settings, "load", lambda: settings.Settings(skills=["Python"], levels=["junior"]))
    monkeypatch.setattr(settings, "cv_text", lambda s: "Python developer")
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1251")
    monkeypatch.setattr(sys, "stdout", console)
    assert truth.main([str(ads)]) == 0
    console.flush()
    report = console.buffer.getvalue().decode("cp1251")
    # The junior title is the user's level, the other one a job of a general board without a level: the right order
    assert "agrees with the author on 1.00 of the pairs (2 ads" in report
    assert "yes   · Your level" in report and "no    · Another level" in report

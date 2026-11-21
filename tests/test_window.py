import os
from pathlib import Path
import sqlite3
import time
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace

import pytest
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QLabel, QPushButton, QStyle, QStyleOptionViewItem,
                               QSystemTrayIcon)

from helpers import use_settings

from job_finder import config, db, grounding, job_cards, settings, settings_window, style, updates, worker
from job_finder.__main__ import tell_running_instance
from job_finder.sources import Job
from job_finder.window import MainWindow, days_waiting, plural_days


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.setattr(config, "CV_PATH", tmp_path / "master_cv.md")  # no CV, so the list is empty
    monkeypatch.setattr(worker.Worker, "start", lambda self: None)
    monkeypatch.setattr(MainWindow, "tray_available", staticmethod(lambda: False))  # the tray has its own tests
    db.init()
    w = MainWindow()
    w.freshness_buttons.button(3).click()  # "All": older tests use fixed dates; freshness tests pick a filter
    yield w
    w.deleteLater()


@pytest.fixture
def tray_window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.setattr(config, "CV_PATH", tmp_path / "master_cv.md")
    monkeypatch.setattr(worker.Worker, "start", lambda self: None)
    monkeypatch.setattr(MainWindow, "tray_available", staticmethod(lambda: True))
    db.init()
    w = MainWindow()
    exits = []
    monkeypatch.setattr(w, "exit_app", lambda: exits.append(True))  # the real one ends the Qt event loop
    w.exits = exits
    yield w
    w.tray.hide()
    w.deleteLater()


def row(url, score, published="2026-10-01"):
    return {"url": url, "source": "Jobicy", "title": f"Job {url}", "company": "ACME", "city": "Prague",
            "published": published, "first_seen": published, "score": score,
            "evaluation": {"score": score, "summary": "ok", "have": ["Python"], "missing": [], "risks": []}}


def titles(w):
    return [w.table.item(i, 0).text() for i in range(w.table.rowCount())]


def show(window, *rows):
    """Rows as the list loads them from the database: the list's own behaviour (order, filters, selection) needs no
    database."""
    window.rows.extend(rows)
    window.render()


def card_row(url, tags, published="2026-10-01"):
    """A row with a card of this version: the user's skills its ad names (spec section 29)."""
    r = row(url, len(tags), published)
    r["evaluation"] = {"score": len(tags), "tags": list(tags), "level": "Junior: named in the title",
                       "badge": "Junior"}
    return r


def list_job(url, title="Junior Python dev", description="Python.", seen=True):
    """A found job with its card of this version, as the worker saves it."""
    s = settings.load() or use_settings(config.CV_PATH)
    job = Job(url=url, source=f"src-{url}", title=title, company="ACME", city="Prague",
              published=date.today().isoformat(), description=description)
    db.save_jobs(job.source, [job])
    card = grounding.card(job, s)
    db.save_evaluation(url, card, worker.scoring_key())
    if seen:
        db.mark_all_seen()
    return card


def test_the_list_holds_the_users_jobs_newest_first(window):
    use_settings(config.CV_PATH)
    for url, score, published in (("a", 2, "2026-10-01"), ("b", 0, "2026-10-01"), ("c", 3, "2026-10-01"),
                                  ("d", 1, "2026-10-05")):
        add_found(url, score, published=published, evaluation={"score": score, "tags": ["Python"] * score,
                                                                "level": ""})
    window.load_rows()
    assert titles(window) == ["Job d", "Job c", "Job a"]  # b is no job for the user: not in the list


def test_selection_kept_when_new_row_arrives(window):
    show(window, row("a", 6))
    window.table.selectRow(0)
    show(window, row("c", 9))
    assert window.current["url"] == "a"
    assert window.table.selectionModel().selectedRows()[0].row() == 1


def test_hide_removes_row(window, monkeypatch):
    hidden = []
    monkeypatch.setattr(db, "hide", hidden.append)
    show(window, row("a", 6))
    show(window, row("c", 9))
    window.table.selectRow(0)
    window.hide_job()
    assert hidden == ["c"]
    assert titles(window) == ["Job a"]
    assert window.current is None


def test_a_job_is_a_card_with_its_level(window):
    r = card_row("a", ["Python"], days_ago(1))
    r["city"] = "Remote (Albania, Andorra, Austria …)"
    show(window, r)
    assert window.table.columnCount() == 1 and window.table.horizontalHeader().isHidden()  # no Tags, no columns
    item = window.table.item(0, 0)
    assert item.text() == "Job a" and item.data(job_cards.META_ROLE) == "ACME · Remote"
    assert (item.data(job_cards.AGE_ROLE), item.data(job_cards.BADGE_ROLE)) == ("1 day ago", "Junior")


def test_empty_state_until_row_selected(window):
    show(window, row("a", 9))
    assert window.pages.currentIndex() == 0  # "Select a job on the left"
    window.table.selectRow(0)
    assert window.pages.currentIndex() == 1
    window.hide_job()
    assert window.pages.currentIndex() == 0


def test_icon_file_has_small_and_large_sizes(app):
    sizes = QIcon(str(config.ICON_PATH)).availableSizes()
    assert QSize(16, 16) in sizes  # window title and taskbar
    assert QSize(256, 256) in sizes  # desktop shortcut


def test_finished_reloads_rows_from_db(window):
    use_settings(config.CV_PATH)  # temporary CV from the fixture
    key = worker.read_cv(settings.load())[1]
    db.save_jobs("Jobicy", [Job(url="a", source="Jobicy", title="Job a", company="ACME", city="Praha",
                                published="2026-10-01", description="")])
    db.save_evaluation("a", row("a", 8)["evaluation"], key)
    db.mark_all_seen()  # this test is about re-reading, not about the "new" mark
    show(window, row("gone", 9))  # gone from the database: vanished from the source or filtered out by location
    window.on_finished()
    assert titles(window) == ["Job a"]


def test_cv_button_opens_one_cv_window(window):
    window.cv_button.click()
    first = window.cv_window
    assert first is not None and first.isVisible()
    window.cv_button.click()
    assert window.cv_window is first  # a second click does not open another window
    first.close()


def test_card_shows_salary_only_when_known(window):
    show(window, row("a", 8) | {"salary": "$2,000–3,000 / month"})
    show(window, row("b", 7))
    window.table.selectRow(0)
    assert window.facts["salary"].text() == "$2,000–3,000 / month" and not window.facts["salary"].isHidden()
    window.table.selectRow(1)
    assert window.facts["salary"].isHidden() and window.fact_names["salary"].isHidden()


def test_settings_button_reloads_and_refreshes_on_city_change(window, monkeypatch):
    s = use_settings(config.CV_PATH)  # temporary CV from the fixture
    window.load_rows()
    refreshed = []
    monkeypatch.setattr(window, "refresh", lambda manual=False: refreshed.append(True))
    new = replace(s, min_tags=2)

    class FakeDialog:  # "Save" in the Settings window writes the settings and closes it
        def __init__(self, current, parent):
            assert current == window.settings

        def exec(self):
            settings.save(new)
            return QDialog.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(settings_window, "SettingsDialog", FakeDialog)
    window.settings_button.click()
    assert window.settings.min_tags == 2 and refreshed == []  # a threshold: only the list is re-read
    assert (window.worker.recount_first, window.worker.skip_fetch) == (False, False)
    new = replace(new, city="Brno")
    window.settings_button.click()
    assert window.settings.city == "Brno" and refreshed == [True]  # where to search changed: a new search
    assert (window.worker.recount_first, window.worker.skip_fetch) == (False, False)  # the cards stay as they are
    new = replace(new, skills=["Python", "SQL"])
    window.settings_button.click()
    assert refreshed == [True, True]  # new skills: the cards are counted again in the background
    assert (window.worker.recount_first, window.worker.skip_fetch) == (True, True)  # with nothing to download


def test_settings_open_while_scoring(window):
    window.refresh()
    assert window.settings_button.isEnabled()  # a refresh doesn't lock them
    window.on_finished()


def test_thresholds_come_from_settings(window):
    use_settings(config.CV_PATH, min_tags=2, stale_days=5, stale_job_days=10)
    add_found("a", 1, published=days_ago(1))
    add_found("b", 2, published=days_ago(11))
    add_found("c", 3, published=days_ago(9))
    window.load_rows()
    assert titles(window) == ["Job c", "Job b"]  # a names too few of the skills
    assert window.table.item(1, 0).foreground().color().name() == style.COLORS["muted"]  # older than 10 days
    assert window.table.item(0, 0).foreground().color().name() != style.COLORS["muted"]
    add_found("x", 8)
    db.apply("x")
    set_applied_at("x", 6)
    window.load_rows()
    window.show_tab(1)
    window.applied_table.selectRow(0)
    assert window.d_stale.text() == "No reply for over 5 days — time to follow up or close it"
    assert not window.d_stale.isHidden()


def add_found(url, score, title=None, company="ACME", new=False, evaluation=None, published="2026-10-01"):
    """A found job in the database with a card under the current key; new=False: already seen."""
    if settings.load() is None:
        use_settings(config.CV_PATH)  # temporary CV and settings
    # Each job gets its own source: save_jobs deactivates a source's jobs missing from the batch
    job = Job(url=url, source=f"src-{url}", title=title or f"Job {url}", company=company, city="Prague",
              published=published, description="")
    db.save_jobs(job.source, [job])
    db.save_evaluation(url, evaluation or row(url, score)["evaluation"], worker.read_cv(settings.load())[1])
    if not new:
        with sqlite3.connect(config.DB_PATH) as conn:
            conn.execute("UPDATE jobs SET seen = 1 WHERE url = ?", (url,))


def applied_titles(w):
    return [w.applied_table.item(i, 1).text() for i in range(w.applied_table.rowCount())]


def test_apply_moves_row_to_applications(window):
    add_found("a", 8)
    add_found("b", 7)
    window.load_rows()
    window.table.selectRow(0)
    window.apply_button.click()
    assert titles(window) == ["Job b"]
    assert applied_titles(window) == ["Job a"]
    assert window.applied_table.item(0, 3).text() == "Waiting"
    assert window.found_tab.text() == "Found · 1"
    assert window.applied_tab.text() == "My applications · 1"


def test_status_buttons_and_return(window):
    add_found("a", 8)
    window.load_rows()
    window.table.selectRow(0)
    window.apply_button.click()
    window.show_tab(1)
    window.applied_table.selectRow(0)
    assert not window.accept_button.isHidden() and window.apply_button.isHidden()
    window.accept_button.click()
    assert window.applied_table.item(0, 3).text() == "Accepted"
    assert "Accepted" in window.d_status.text()  # the card stayed on this application and updated
    window.reject_button.click()
    assert window.applied_table.item(0, 3).text() == "Rejected"
    window.unapply_button.click()
    assert applied_titles(window) == []
    assert titles(window) == ["Job a"]
    assert window.applied_tab.text() == "My applications · 0"


def test_repost_marked(window):
    add_found("old", 8, title="Python Dev", company="ACME")
    window.load_rows()
    window.table.selectRow(0)
    window.apply_button.click()
    add_found("new", 7, title="python  dev", company=" acme ")  # the same job with a new link
    window.load_rows()
    assert titles(window) == ["↻ python  dev"]
    window.table.selectRow(0)
    assert not window.d_notice.isHidden()
    applied_at = date.today().isoformat()
    assert window.d_notice.text() == f'You already applied to "Python Dev" at ACME on {applied_at} — status: waiting'


def test_card_extras_reset_between_rows(window):
    add_found("old", 8, title="Python Dev")
    add_found("plain", 6, title="Other")
    window.load_rows()
    window.table.selectRow(0)
    window.apply_button.click()
    add_found("new", 7, title="Python Dev")
    window.load_rows()
    window.table.selectRow(0)  # reposted, with the yellow notice
    assert not window.d_notice.isHidden()
    window.table.selectRow(1)  # a regular found job
    assert window.d_notice.isHidden() and window.d_status.isHidden()
    assert not window.apply_button.isHidden() and window.accept_button.isHidden()


def test_new_found_row_keeps_application_selected(window):
    add_found("a", 8)
    window.load_rows()
    window.table.selectRow(0)
    window.apply_button.click()
    window.show_tab(1)
    window.applied_table.selectRow(0)
    show(window, row("fresh", 9))  # the background refresh sent a new found job
    assert window.current["url"] == "a"


def set_applied_at(url, days_ago):
    with sqlite3.connect(config.DB_PATH) as conn:
        conn.execute("UPDATE jobs SET applied_at = ? WHERE url = ?",
                     ((date.today() - timedelta(days=days_ago)).isoformat(), url))


def test_days_waiting_and_plural():
    assert days_waiting("2026-09-22", date(2026, 10, 13)) == 21
    assert [plural_days(n) for n in (0, 1, 2, 11, 21)] == ["0 days", "1 day", "2 days", "11 days", "21 days"]


def test_new_rows_marked_and_counted(window):
    add_found("a", 8, new=True)
    add_found("b", 7)
    window.load_rows()
    assert titles(window) == ["• Job a", "Job b"]
    assert window.table.item(0, 0).font().bold() and not window.table.item(1, 0).font().bold()
    assert window.found_tab.text() == "Found · 2 (+1)"


def test_job_arriving_during_refresh_is_marked(window):
    window.load_rows()
    add_found("x", 9, new=True)  # the background refresh saved a new job after the list was loaded
    window.on_listed(["x"])
    assert titles(window) == ["• Job x"]


def test_status_buttons_show_only_other_statuses(window):
    add_found("a", 8)
    window.load_rows()
    window.table.selectRow(0)
    window.apply_button.click()
    window.show_tab(1)
    window.applied_table.selectRow(0)
    visible = lambda: {s for s, b in window.status_buttons.items() if not b.isHidden()}
    assert visible() == {"accepted", "rejected"}
    window.reject_button.click()
    assert visible() == {"applied", "accepted"}
    window.waiting_button.click()
    assert window.applied_table.item(0, 3).text() == "Waiting"
    assert visible() == {"accepted", "rejected"}


def test_waiting_days_and_stale_highlight(window):
    add_found("old", 8)
    add_found("fresh", 7)
    add_found("done", 6)
    for url in ("old", "fresh", "done"):
        db.apply(url)
    set_applied_at("old", 20)
    set_applied_at("fresh", 3)
    set_applied_at("done", 30)
    db.set_status("done", "rejected")
    window.load_rows()
    cells = {window.applied_table.item(i, 1).text(): window.applied_table.item(i, 4)
             for i in range(window.applied_table.rowCount())}
    assert cells["Job old"].text() == "20"
    assert cells["Job old"].foreground().color().name() == style.COLORS["notice_text"]
    assert cells["Job fresh"].text() == "3"
    assert cells["Job fresh"].foreground().color().name() != style.COLORS["notice_text"]
    assert cells["Job done"].text() == "—"
    window.show_tab(1)
    old_row = [r["url"] for r in window.applied].index("old")
    window.applied_table.selectRow(old_row)
    assert "20 days" in window.d_status.text() and not window.d_stale.isHidden()
    assert window.d_stale.text() == "No reply for over 14 days — time to follow up or close it"  # the default
    window.reject_button.click()  # the outcome arrived: the hint is no longer needed
    assert window.d_stale.isHidden() and "days" not in window.d_status.text()


def test_notes_saved_on_row_switch(window):
    add_found("a", 8)
    add_found("b", 7)
    for url in ("a", "b"):
        db.apply(url)
    window.load_rows()
    window.show_tab(1)
    index = {r["url"]: i for i, r in enumerate(window.applied)}
    window.applied_table.selectRow(index["a"])
    assert not window.notes_box.isHidden()
    window.notes.setPlainText("Emailed HR on 30.09")
    window.applied_table.selectRow(index["b"])  # before the save delay fires
    assert {r["url"]: r["notes"] for r in db.list_applied()}["a"] == "Emailed HR on 30.09"
    assert window.notes.toPlainText() == ""
    window.applied_table.selectRow(index["a"])
    assert window.notes.toPlainText() == "Emailed HR on 30.09"


def test_close_saves_notes_and_marks_seen(window):
    add_found("a", 8)
    add_found("n", 7, new=True)
    db.apply("a")
    window.load_rows()
    window.show_tab(1)
    window.applied_table.selectRow(0)
    window.notes.setPlainText("Interview on Friday")
    window.show()
    window.close()
    assert db.list_applied()[0]["notes"] == "Interview on Friday"
    assert db.unseen_urls() == set()


def test_english_window_texts(window):
    assert window.windowTitle() == "Job Finder"
    assert window.refresh_button.text() == "Refresh" and window.cv_button.text() == "My CV"
    headers = lambda table: [table.horizontalHeaderItem(i).text() for i in range(table.columnCount())]
    assert window.hide_gone_button.text() == "Hide removed"
    assert headers(window.applied_table) == ["Applied", "Job", "Company", "Status", "Days waiting"]  # no Score
    assert [b.text() for b in (window.open_button, window.apply_button, window.hide_button,
                               window.unapply_button)] == ["Open job", "I applied", "Hide", "Back to found"]


def test_application_card_fits_window_width(window):
    add_found("a", 8, title="Junior Python Backend Developer (Django, FastAPI, PostgreSQL)")
    for i in range(12):
        add_found(f"x{i}", 6)
        db.apply(f"x{i}")
    db.apply("a")
    window.load_rows()
    window.show_tab(1)
    window.applied_table.selectRow([r["url"] for r in window.applied].index("a"))
    window.show()
    assert window.applied_tab.text() == "My applications · 13"
    assert window.minimumSizeHint().width() <= 1200


def test_a_long_remote_place_is_just_remote_in_the_list(window):
    long_city = row("a", 8)
    long_city["city"] = "Remote: APAC, EMEA, LATAM, Canada, USA, Australia, New Zealand"
    show(window, long_city)
    assert window.table.item(0, 0).data(job_cards.META_ROLE) == "ACME · Remote"
    window.table.selectRow(0)
    assert window.facts["city"].text() == long_city["city"]  # the card on the right keeps all of it


def bar_texts(rows):
    return [(rows.itemAt(i).widget().findChild(QLabel, "barName").text(),
             rows.itemAt(i).widget().findChild(QLabel, "barCount").text()) for i in range(rows.count())]


def test_insights_tab_counts_what_the_listed_ads_name(window):
    use_settings(config.CV_PATH, skills=["Python", "Docker"])
    list_job("a", description="Python, AWS and Kubernetes (k8s).")
    list_job("b", description="Python and AWS.")
    list_job("c", title="Senior Python dev", description="Go and Rust.")  # not in the list: not counted
    window.load_rows()
    window.insights_tab.click()
    assert window.views.currentIndex() == 1 and not window.insights_cards.isHidden()
    assert bar_texts(window.missing_rows) == [("AWS", "2"), ("Kubernetes", "1")]
    assert bar_texts(window.required_rows)[:2] == [("AWS", "2"), ("✓ Python", "2")]
    assert window.insights_note.text() == "Based on the 2 jobs in your list"
    window.applied_tab.click()
    assert window.views.currentIndex() == 0 and window.lists.currentIndex() == 1
    window.found_tab.click()
    assert window.views.currentIndex() == 0 and window.lists.currentIndex() == 0


def test_insights_without_jobs(window):
    window.insights_tab.click()
    assert window.insights_message.text() == "No jobs in your list yet"
    assert window.insights_cards.isHidden()


def test_insights_recounted_after_refresh(window):
    use_settings(config.CV_PATH)
    list_job("a", description="Python and AWS.")
    window.load_rows()
    window.insights_tab.click()
    list_job("b", description="Python, AWS and Docker.")  # the background refresh listed one more
    window.on_finished()
    assert window.views.currentIndex() == 1
    assert bar_texts(window.missing_rows) == [("AWS", "2"), ("Docker", "1")]
    window.found_tab.click()
    window.on_finished()
    assert window.views.currentIndex() == 0  # a finished refresh does not switch the view


def test_insights_page_does_not_raise_window_minimum(window):
    # Twenty rows of fixed-width bars must not make the whole window impossible to shrink on any tab
    names = ["AWS", "Azure", "GCP", "Kubernetes", "Docker", "Terraform", "Linux", "Git", "JavaScript", "TypeScript",
             "React", "Vue", "Angular", "Java", "Go", "Rust", "PHP", "Ruby", "Kotlin", "Swift"]
    list_job("a", description="Python, " + ", ".join(names) + ".")
    window.load_rows()
    window.show()  # layouts are only recalculated for a shown window
    QApplication.processEvents()
    before = window.minimumSizeHint()
    window.insights_tab.click()
    QApplication.processEvents()
    window.found_tab.click()
    QApplication.processEvents()
    after = window.minimumSizeHint()
    assert after.width() <= max(before.width(), 700) and after.height() <= max(before.height(), 450)


def days_ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def test_the_card_shows_the_age_and_reposted(window):
    bumped = row("b", 7, days_ago(0))
    bumped["first_seen"] = days_ago(30)
    for r in (row("a", 8, days_ago(0)), bumped, row("c", 6, days_ago(25))):
        show(window, r)
    posted = {window.table.item(i, 0).text(): window.table.item(i, 0).data(job_cards.AGE_ROLE)
              for i in range(window.table.rowCount())}
    assert posted == {"Job a": "today", "Job b": "30 days ago · reposted", "Job c": "25 days ago"}
    stale = next(i for i in range(window.table.rowCount()) if window.table.item(i, 0).text() == "Job c")
    assert window.table.item(stale, 0).foreground().color().name() == style.COLORS["muted"]


def test_filters_change_visible_rows_and_the_list_is_always_newest_first(window):
    other = row("b", 6, days_ago(1))
    other["company"] = "Globex"
    for r in (row("a", 9, days_ago(20)), other, row("c", 7, days_ago(3))):
        show(window, r)
    window.search.setText("globex")
    assert titles(window) == ["Job b"]
    assert not [label for label in window.found_card.findChildren(QLabel) if label.text().endswith(" shown")]
    window.search.setText("")
    window.freshness_buttons.button(0).click()  # 7d
    assert titles(window) == ["Job b", "Job c"]  # newest first
    assert not [button for button in window.findChildren(QPushButton) if button.text() in ("Newest", "Best")]
    window.search.setText("nothing like this")
    assert window.no_match.text() == "No jobs match the filters"
    assert not window.no_match.isHidden() and window.table.isHidden()


def test_selection_maps_to_visible_row(window):
    for url in ("a", "b", "c"):
        r = row(url, 7, days_ago(1))
        r["company"] = "Globex" if url == "b" else "ACME"
        show(window, r)
    window.search.setText("globex")
    window.table.selectRow(0)
    assert window.current["url"] == "b"


def test_selection_cleared_when_filtered_out(window):
    show(window, row("a", 7, days_ago(1)))
    window.table.selectRow(0)
    window.search.setText("zzz")
    assert window.current is None


def test_new_evaluation_respects_filters(window):
    window.freshness_buttons.button(0).click()  # 7d
    show(window, row("old", 8, days_ago(20)))
    assert titles(window) == [] and [r["url"] for r in window.rows] == ["old"]


def test_card_published_shows_site_date_and_first_seen(window):
    r = row("a", 8, days_ago(0))
    r["first_seen"] = days_ago(30)
    show(window, r)
    window.table.selectRow(0)
    assert window.facts["published"].text() == f"{days_ago(0)} (today) · first seen 30 days ago"


def set_description(url, text):
    with sqlite3.connect(config.DB_PATH) as conn:
        conn.execute("UPDATE jobs SET description = ? WHERE url = ?", (text, url))


def test_the_card_shows_the_ad(window):
    add_found("a", 8)
    add_found("b", 7)
    set_description("a", "Build REST APIs")
    set_description("b", "Write tests")
    window.load_rows()
    window.table.selectRow(0)
    assert not window.d_description.isHidden() and "Build " in window.d_description.text()
    window.table.selectRow(1)
    assert "Write " in window.d_description.text() and "Build" not in window.d_description.text()


def test_close_during_refresh_asks(window, monkeypatch):
    marked = []
    monkeypatch.setattr(db, "mark_all_seen", lambda: marked.append(True))
    window.show()
    window.refreshing = True
    monkeypatch.setattr(window, "confirm_close", lambda: False)
    window.close()
    assert window.isVisible() and marked == []
    monkeypatch.setattr(window, "confirm_close", lambda: True)
    window.close()
    assert not window.isVisible() and marked == [True]


def test_close_without_refresh_does_not_ask(window, monkeypatch):
    asked = []
    monkeypatch.setattr(window, "confirm_close", lambda: asked.append(True) or True)
    window.refresh()
    assert window.refreshing
    window.on_finished()
    window.show()
    window.close()
    assert asked == [] and not window.refreshing


def test_undo_hide(window):
    add_found("a", 8)
    add_found("b", 7)
    window.load_rows()
    window.table.selectRow(0)
    window.hide_button.click()
    assert not window.undo_toast.isHidden() and window.undo_label.text() == "Hidden: Job a"
    window.undo_button.click()
    assert titles(window) == ["Job a", "Job b"] and window.current["url"] == "a"
    assert window.undo_toast.isHidden()
    window.hide_button.click()  # "a" is selected again
    window.undo_timer.timeout.emit()
    assert window.undo_toast.isHidden()
    window.table.selectRow(0)  # "b"
    window.hide_button.click()  # a newer hide replaces the older undo
    window.undo()
    assert titles(window) == ["Job b"]


def test_undo_for_filtered_job_does_not_crash(window):
    add_found("a", 8)
    window.load_rows()
    window.table.selectRow(0)
    window.hide_button.click()
    window.search.setText("zzz")
    window.undo()
    assert [r["url"] for r in window.rows] == ["a"] and window.current is None


def test_closed_mark_only_for_jobs_still_searched(window):
    s = use_settings(config.CV_PATH)  # temporary CV from the fixture; Praha, remote is fine
    key = worker.read_cv(s)[1]
    for url, source, city in [("up", "Úřad práce", "Prague"), ("jy", "Jobicy", "Remote")]:
        db.save_jobs(source, [Job(url=url, source=source, title=f"Dev {url}", company=url, city=city,
                                  published="2026-10-01", description="")])
        db.save_evaluation(url, row(url, 8)["evaluation"], key)
        db.apply(url)
        db.save_jobs(source, [])  # gone from the source's results

    def marks():
        window.load_rows()
        return sorted(window.applied_table.item(i, 1).text() for i in range(window.applied_table.rowCount()))

    assert marks() == ["⊘ Dev jy", "⊘ Dev up"]
    settings.save(replace(s, city="Brno"))  # Prague jobs are not searched for any more; remote ones still are
    assert marks() == ["Dev up", "⊘ Dev jy"]
    settings.save(replace(s, city="Brno", remote=False))
    assert marks() == ["Dev jy", "Dev up"]


def test_settings_save_reloads_open_cv_window(window, monkeypatch, tmp_path):
    s = use_settings(config.CV_PATH, text="First CV")
    window.load_rows()
    window.cv_button.click()
    other = tmp_path / "other.md"
    other.write_text("Second CV", encoding="utf-8")

    class FakeDialog:  # "Save" in the Settings window picks another CV file
        def __init__(self, current, parent):
            pass

        def exec(self):
            settings.save(replace(s, cv_path=str(other)))
            return QDialog.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(settings_window, "SettingsDialog", FakeDialog)
    monkeypatch.setattr(window, "refresh", lambda manual=False: None)
    window.settings_button.click()
    assert "Second CV" in window.cv_window.body.toPlainText()
    window.cv_window.close()
    reloads = []  # an error raised inside a Qt slot would not reach pytest, so calls are recorded
    monkeypatch.setattr(window.cv_window, "reload", lambda: reloads.append(True))
    window.settings_button.click()
    assert reloads == []  # a closed window is read again when it is opened


def test_closed_application_marked(window):
    use_settings(config.CV_PATH)  # temporary CV from the fixture
    key = worker.read_cv(settings.load())[1]
    for url, source, title in [("jb", "Jobicy", "Dev JB"), ("him", "Himalayas", "Dev H")]:
        db.save_jobs(source, [Job(url=url, source=source, title=title, company=url, city="Prague",
                                  published="2026-10-01", description="")])
        db.save_evaluation(url, row(url, 8)["evaluation"], key)
        db.apply(url)
        db.save_jobs(source, [])  # gone from the source's results
    window.load_rows()
    window.show_tab(1)
    by_title = {window.applied_table.item(i, 1).text(): i for i in range(window.applied_table.rowCount())}
    assert set(by_title) == {"⊘ Dev JB", "Dev H"}
    window.applied_table.selectRow(by_title["⊘ Dev JB"])
    assert not window.d_closed.isHidden()
    assert window.d_closed.text() == "No longer listed on Jobicy — probably filled"
    window.applied_table.selectRow(by_title["Dev H"])
    assert window.d_closed.isHidden()


def test_undo_toast_stays_usable_after_tab_switch_and_resize(window):
    add_found("a", 8, title="A very long job title that keeps going " * 4)
    add_found("b", 7)
    window.load_rows()
    window.show()
    QApplication.processEvents()
    window.table.selectRow(0)
    window.hide_button.click()
    window.show_tab(1)  # a trip to another tab within the 10 s
    window.show_tab(0)
    QApplication.processEvents()
    card = window.found_card
    center = window.undo_button.mapTo(card, window.undo_button.rect().center())
    assert card.childAt(center) is window.undo_button  # on top, so a click reaches Undo
    window.resize(900, 600)
    QApplication.processEvents()
    assert card.rect().contains(window.undo_toast.geometry())  # long title elided, toast kept inside


def test_close_hides_to_tray_and_marks_seen(tray_window, monkeypatch):
    actions = [action.text() for action in tray_window.tray.contextMenu().actions()]
    assert actions == ["Open Job Finder", "Refresh now", "", "Quit"]
    messages = []
    monkeypatch.setattr(tray_window.tray, "showMessage", lambda *args: messages.append(args[1]))
    db.save_jobs("Jobicy", [Job(url="a", source="Jobicy", title="Dev", company="A", city="", published="",
                                description="")])
    db.save_evaluation("a", row("a", 8)["evaluation"], "key")  # shown in the list (one without a card stays new)
    tray_window.refreshing = True
    tray_window.show()
    tray_window.close()
    assert not tray_window.isVisible() and tray_window.exits == []  # still running
    assert db.unseen_urls() == set()  # what was in the list is no longer new
    assert len(messages) == 1 and "Quit" in messages[0]  # how to close it, once per run
    tray_window.show_window()
    tray_window.close()
    assert len(messages) == 1


def test_close_without_tray_quits(window):
    assert window.tray is None
    window.show()
    window.close()
    assert not window.isVisible()


def test_quit_closes_for_real(tray_window, monkeypatch):
    tray_window.refreshing = True
    monkeypatch.setattr(tray_window, "confirm_close", lambda: False)
    tray_window.quit_app()
    assert tray_window.exits == [] and not tray_window.quitting  # "Cancel": the app keeps running
    monkeypatch.setattr(tray_window, "confirm_close", lambda: True)
    tray_window.quit_app()
    assert tray_window.exits == [True] and not tray_window.tray.isVisible()
    assert QApplication.quitOnLastWindowClosed() is False  # with a tray only Quit ends the app


def test_auto_refresh_skips_a_running_refresh(tray_window, monkeypatch):
    assert tray_window.auto_timer.isActive() and tray_window.auto_timer.interval() == 3 * 3600 * 1000
    started = []
    monkeypatch.setattr(worker.Worker, "start", lambda self: started.append(True))
    tray_window.auto_refresh()
    assert started == [True]
    tray_window.auto_refresh()
    tray_window.refresh_now()  # "Refresh now" in the tray menu
    assert started == [True]  # one refresh at a time
    tray_window.on_finished()
    tray_window.refresh_now()
    assert started == [True, True]


def test_notification_for_new_jobs_when_window_inactive(tray_window, monkeypatch):
    use_settings(config.CV_PATH)
    messages = []
    monkeypatch.setattr(tray_window.tray, "showMessage", lambda *args: messages.append(args[1]))
    tray_window.refresh()
    list_new(tray_window, "a")
    list_new(tray_window, "b", "Senior Python dev")  # not for the user: not in the list, not told about
    tray_window.on_finished()
    assert messages == ["1 new job for you"]
    tray_window.refresh()
    list_new(tray_window, "c")
    monkeypatch.setattr(tray_window, "isActiveWindow", lambda: True)
    tray_window.on_finished()
    assert len(messages) == 1  # the window is in front: the list shows them
    monkeypatch.setattr(tray_window, "isActiveWindow", lambda: False)
    db.mark_all_seen()
    tray_window.refresh()
    tray_window.on_listed(["c"])  # given its card again (a new version), but already seen
    tray_window.on_finished()
    assert len(messages) == 1
    tray_window.refresh()
    list_new(tray_window, "e")
    list_new(tray_window, "f")
    tray_window.on_finished()
    assert messages[-1] == "2 new jobs for you"


def list_new(window, url, title="Junior Python dev"):
    """A job that arrived during the current refresh: the program has given it its card."""
    card = list_job(url, title, seen=False)
    window.on_listed([url] if card["score"] else [])


def test_notification_ignores_jobs_seen_before_hiding(tray_window, monkeypatch):
    use_settings(config.CV_PATH)
    messages = []
    monkeypatch.setattr(tray_window.tray, "showMessage", lambda *args: messages.append(args[1]))
    tray_window.show()
    tray_window.refresh()
    list_new(tray_window, "a")  # it appears in the list while the window is open
    tray_window.close()  # hidden: what was in the list counts as seen
    tray_window.on_finished()
    assert not [m for m in messages if "for you" in m]  # only the "keeps running in the tray" hint


def test_second_launch_opens_the_running_window(tray_window, monkeypatch):
    name = f"job_finder_test_{os.getpid()}"
    opened = []
    monkeypatch.setattr(tray_window, "show_window", lambda: opened.append(True))
    tray_window.listen_for_launches(name)
    assert tell_running_instance(name)  # the second launch hands over and quits quietly
    for _ in range(100):
        QApplication.processEvents()
        if opened:
            break
        time.sleep(0.02)
    assert opened == [True]
    assert not tell_running_instance(name + "_nobody")  # nothing running: the old message is shown


def test_refresh_never_runs_twice(tray_window, monkeypatch):
    starts = []
    monkeypatch.setattr(worker.Worker, "start", lambda self: starts.append(True))
    s = use_settings(config.CV_PATH)
    tray_window.load_rows()
    tray_window.refresh()
    assert not tray_window.refresh_action.isEnabled()  # "Refresh now" in the tray menu
    tray_window.refresh()  # e.g. the timer fired while the Settings window was open
    assert starts == [True]

    class FakeDialog:  # saved during the running pass: the search changed
        def __init__(self, current, parent):
            pass

        def exec(self):
            settings.save(replace(s, city="Brno"))
            return QDialog.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(settings_window, "SettingsDialog", FakeDialog)
    tray_window.open_settings()
    assert starts == [True]
    tray_window.on_finished()  # one more pass with the new settings
    assert starts == [True, True]
    tray_window.on_finished()
    assert starts == [True, True] and tray_window.refresh_action.isEnabled()


def test_show_window_keeps_maximized(tray_window):
    tray_window.showMaximized()
    tray_window.close()
    tray_window.show_window()
    assert tray_window.isVisible() and tray_window.isMaximized()


def test_tray_clicks(tray_window, monkeypatch):
    opened = []
    monkeypatch.setattr(tray_window, "show_window", lambda: opened.append(True))
    tray_window.on_tray_activated(QSystemTrayIcon.Context)  # the right click opens the menu, not the window
    tray_window.on_tray_activated(QSystemTrayIcon.Trigger)
    assert opened == [True]
    monkeypatch.setattr(tray_window.tray, "showMessage", lambda *args: None)
    tray_window.show()
    tray_window.close()  # the "keeps running in the tray" hint
    tray_window.tray.messageClicked.emit()
    assert opened == [True]  # clicking the hint does not bring back the window just closed
    use_settings(config.CV_PATH)
    tray_window.refresh()
    list_new(tray_window, "a")
    tray_window.on_finished()  # "1 new job for you"
    tray_window.tray.messageClicked.emit()
    assert opened == [True, True]


def test_gone_job_shown_muted_with_a_note(window):
    add_found("a", 8)
    add_found("b", 7)
    with sqlite3.connect(config.DB_PATH) as conn:  # fresh jobs: muted only because one of them is gone
        conn.execute("UPDATE jobs SET published = ?, first_seen = ?", (date.today().isoformat(),) * 2)
    db.save_jobs("src-a", [])  # "a" is no longer in its source's list
    window.load_rows()
    rows = {window.table.item(i, 0).text(): i for i in range(window.table.rowCount())}
    assert set(rows) == {"Job a", "Job b"}  # still in the list for a week
    gone = rows["Job a"]
    assert "no longer listed" in window.table.item(gone, 0).data(job_cards.AGE_ROLE)
    assert window.table.item(gone, 0).foreground().color().name() == style.COLORS["muted"]
    window.table.selectRow(gone)
    assert not window.d_gone.isHidden() and "src-a" in window.d_gone.text() and "check" in window.d_gone.text()
    assert "no longer listed" not in window.table.item(rows["Job b"], 0).data(job_cards.AGE_ROLE)
    assert window.table.item(rows["Job b"], 0).foreground().color().name() != style.COLORS["muted"]
    window.table.selectRow(rows["Job b"])
    assert window.d_gone.isHidden()


def test_hide_removed_takes_gone_jobs_out_of_the_list(window, app):
    add_found("a", 8)
    add_found("b", 7)
    db.save_jobs("src-a", [])  # "a" is no longer in its source's list
    window.load_rows()
    assert sorted(titles(window)) == ["Job a", "Job b"] and not window.hide_gone_button.isChecked()
    window.hide_gone_button.click()
    assert titles(window) == ["Job b"] and window.found_tab.text() == "Found · 1"
    assert settings.load().hide_gone  # remembered
    again = MainWindow()
    again.freshness_buttons.button(3).click()
    assert again.hide_gone_button.isChecked() and titles(again) == ["Job b"]
    again.hide_gone_button.click()
    assert sorted(titles(again)) == ["Job a", "Job b"] and not settings.load().hide_gone
    again.deleteLater()


def test_gone_remote_job_hidden_when_remote_is_off(window):
    s = use_settings(config.CV_PATH)
    key = worker.read_cv(s)[1]
    db.save_jobs("Remote OK", [Job(url="r", source="Remote OK", title="Remote dev", company="R", city="Remote",
                                   published=date.today().isoformat(), description="")])
    db.save_evaluation("r", row("r", 8)["evaluation"], key)
    settings.save(replace(s, remote=False))
    db.save_jobs("Remote OK", [], fetched=False)  # not fetched with remote off: not "gone", just not searched for
    window.load_rows()
    assert window.rows == []


def test_update_button_opens_the_release_page(window, monkeypatch):
    monkeypatch.setattr(MainWindow, "updates_on", True)
    monkeypatch.setattr(updates, "start_thread", lambda target: target())  # no thread in tests
    monkeypatch.setattr(updates, "check", lambda current=None: updates.Release("9.0.0"))  # no setup to download
    assert window.update_button.isHidden()
    window.check_updates()
    assert not window.update_button.isHidden()
    assert window.update_button.text() == "Update to 9.0.0"
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    window.update_button.click()
    assert opened == [config.RELEASES_PAGE]


def test_no_update_check_when_run_from_the_sources(window, monkeypatch):
    monkeypatch.setattr(MainWindow, "updates_on", False)  # the sources are updated with git
    started = []
    monkeypatch.setattr(updates, "start_thread", lambda target: started.append(target))
    window.check_updates()
    assert started == []
    assert window.update_button.isHidden()


def test_update_checked_with_every_auto_refresh(tray_window, monkeypatch):
    monkeypatch.setattr(MainWindow, "updates_on", True)
    checks = []
    monkeypatch.setattr(updates, "start_thread", lambda target: checks.append(target))
    tray_window.auto_timer.timeout.emit()
    assert len(checks) == 1


def test_update_notified_once_from_the_tray(tray_window, monkeypatch):
    messages, opened = [], []
    monkeypatch.setattr(tray_window.tray, "showMessage", lambda *args: messages.append(args[1]))
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    monkeypatch.setattr(tray_window, "isActiveWindow", lambda: False)
    tray_window.on_update("9.0.0")
    assert messages == ["Version 9.0.0 is out. Click here to download it."]
    tray_window.tray.messageClicked.emit()
    assert opened == [config.RELEASES_PAGE]
    tray_window.on_update("9.0.0")  # the next check finds the same version
    assert len(messages) == 1
    tray_window.on_update("9.1.0")
    assert len(messages) == 2
    assert tray_window.update_button.text() == "Update to 9.1.0"
    monkeypatch.setattr(tray_window, "isActiveWindow", lambda: True)
    tray_window.on_update("9.2.0")  # the window is in front: the button is enough
    assert len(messages) == 2


def test_tray_tooltip_shows_the_version(tray_window):
    assert tray_window.tray.toolTip() == f"Job Finder {config.VERSION}"


def test_status_stays_one_line(window):
    window.resize(1200, 750)
    window.show()

    def shown():  # what is painted; text() is the whole status
        return QLabel.text(window.status_label)

    error = "LM Studio: model failed to load: " + "\n".join(f"line {i} of a long error from LM Studio" for i in range(60))
    window.status_label.setText(error)
    height = window.status_label.fontMetrics().height()
    assert window.status_label.sizeHint().height() <= 2 * height
    assert shown().endswith("…")
    assert "\n" not in shown()
    assert window.status_label.toolTip() == error
    assert window.status_label.text() == error
    window.status_label.setText("Done: 3 jobs for you")
    assert shown() == "Done: 3 jobs for you"
    assert window.status_label.toolTip() == ""


def test_card_names_the_site_behind_junior_guru(window):
    show(window, row("https://www.linkedin.com/jobs/view/1/", 8) | {"source": "junior.guru"})
    window.table.selectRow(0)
    assert window.facts["source"].text() == "junior.guru (from LinkedIn)"


def test_the_card_of_an_old_score_shows_the_job_and_its_ad(window):
    show(window, card_row("new", ["Python"], "2026-10-02"), row("old", 9))  # e.g. an application of 1.6
    window.table.selectRow(0)
    assert window.current["url"] == "new"
    assert (window.facts["level"].text(), window.facts["tags"].text()) == ("Junior: named in the title", "Python")
    assert not window.facts["level"].isHidden() and not window.fact_names["tags"].isHidden()
    window.table.selectRow(1)
    assert window.current["url"] == "old"
    assert window.facts["level"].isHidden() and window.fact_names["tags"].isHidden()  # no card of this version


SETUP_PATH = str(Path("C:/Users/me/AppData/Local/Job Finder/update/JobFinder-Setup-9.0.0.exe"))


@pytest.fixture
def applied(monkeypatch):
    calls = []
    monkeypatch.setattr(updates, "apply", lambda setup, restart=True: calls.append((str(setup), restart)))
    return calls


def test_restart_to_update(tray_window, applied):
    tray_window.on_update_ready("9.0.0", SETUP_PATH)  # downloaded in the background
    assert not tray_window.update_button.isHidden()
    assert tray_window.update_button.text() == "Restart to update"
    tray_window.update_button.click()
    assert applied == [(SETUP_PATH, True)] and tray_window.exits == [True]


def test_restart_to_update_asks_while_scoring(tray_window, applied, monkeypatch):
    tray_window.on_update_ready("9.0.0", SETUP_PATH)
    tray_window.refreshing = True
    monkeypatch.setattr(tray_window, "confirm_close", lambda: False)  # "Cancel"
    tray_window.update_button.click()
    assert applied == [] and tray_window.exits == []


def test_quit_installs_a_downloaded_update(tray_window, applied):
    tray_window.on_update_ready("9.0.0", SETUP_PATH)
    tray_window.quit_app()
    assert applied == [(SETUP_PATH, False)] and tray_window.exits == [True]  # installed, not opened again


def test_quit_without_an_update_installs_nothing(tray_window, applied):
    tray_window.quit_app()
    assert applied == [] and tray_window.exits == [True]


def test_ready_update_notified_once_from_the_tray(tray_window, applied, monkeypatch):
    messages = []
    monkeypatch.setattr(tray_window.tray, "showMessage", lambda *args: messages.append(args[1]))
    monkeypatch.setattr(tray_window, "isActiveWindow", lambda: False)
    tray_window.on_update_ready("9.0.0", SETUP_PATH)
    tray_window.on_update_ready("9.0.0", SETUP_PATH)  # the next check finds it downloaded already
    assert messages == ["Version 9.0.0 is ready. Click here to restart and update."]
    tray_window.tray.messageClicked.emit()
    assert applied == [(SETUP_PATH, True)]


def test_the_list_needs_no_readable_cv(window):
    use_settings(config.CV_PATH)
    add_found("a", 8)
    config.CV_PATH.unlink()  # the file and its copy are gone
    if config.CV_COPY.exists():
        config.CV_COPY.unlink()
    window.load_rows()
    assert titles(window) == ["Job a"] and window.cv_skills == frozenset()
    window.table.selectRow(0)
    assert window.pages.currentIndex() == 1  # the card opens: the ad without the CV's colours


def test_empty_applications_explain_themselves(window):
    window.applied_tab.click()
    assert window.applied_pages.currentIndex() == 1
    assert "I applied" in window.applied_empty.text()
    window.found_tab.click()


def background_pass(window, monkeypatch):
    """The pass the window starts runs at once, here, as the background thread would run it, without a download
    (the search is the same). Returns how many passes ran."""
    from job_finder import sources
    monkeypatch.setattr(sources, "fetch_all", lambda s: pytest.fail("the same search: nothing to download"))
    passes = []

    def run(self):
        passes.append(True)
        self.status.emit(self._refresh())
        self.finished.emit()

    monkeypatch.setattr(worker.Worker, "start", run)
    return passes


def saving_settings(monkeypatch, new):
    """The Settings window replaced by one whose Save writes new."""
    class FakeDialog:
        def __init__(self, current, parent):
            pass

        def exec(self):
            settings.save(new)
            return QDialog.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(settings_window, "SettingsDialog", FakeDialog)


def test_saving_new_settings_restarts_the_scoring(window, monkeypatch):
    s = use_settings(config.CV_PATH)
    window.load_rows()
    cancelled, passes = [], []
    monkeypatch.setattr(window.worker, "cancel", lambda: cancelled.append(True))
    window.refresh()
    saving_settings(monkeypatch, replace(s, city="Brno"))
    window.settings_button.click()
    assert cancelled == [True]  # stops after its download
    monkeypatch.setattr(worker.Worker, "start", lambda self: passes.append(True))
    window.on_finished()
    assert passes == [True]  # a new pass with the new settings


def test_a_new_cv_changes_only_the_colours_of_the_ad(window, monkeypatch, tmp_path):
    use_settings(config.CV_PATH)
    add_found("a", 1)
    window.load_rows()
    other = tmp_path / "other.md"
    other.write_text("Senior SQL analyst", encoding="utf-8")
    saving_settings(monkeypatch, settings.store_cv(replace(settings.load(), cv_path=str(other)), "Senior SQL analyst"))
    monkeypatch.setattr(window, "refresh", lambda: pytest.fail("the list doesn't depend on the CV"))
    window.settings_button.click()
    assert titles(window) == ["Job a"] and window.cv_skills == {"SQL"}


def test_new_skills_count_the_cards_again_without_a_download(window, monkeypatch):
    s = use_settings(config.CV_PATH)  # skills: Python
    list_job("j", description="Python and SQL.")
    window.load_rows()
    window.table.selectRow(0)
    assert window.facts["tags"].text() == "Python"
    saving_settings(monkeypatch, replace(s, skills=["Python", "SQL"]))
    passes = background_pass(window, monkeypatch)
    window.settings_button.click()
    assert passes == [True] and window.status_label.text() == "Done: 1 job for you"
    window.table.clearSelection()
    window.table.selectRow(0)
    assert window.facts["tags"].text() == "Python · SQL"


def test_the_description_keeps_its_layout_and_colours_technologies(window):
    list_job("d", description="## Requirements\n• Python\n• Docker\n\nWe build things.")
    window.load_rows()
    window.table.selectRow(0)
    shown = window.d_description.text()
    assert window.d_description.textFormat() == Qt.RichText
    assert "font-weight:700'>Requirements</p>" in shown and shown.count("<li") == 2
    assert f"color:{style.SKILL_COLOR}; font-weight:600'>Python<" in shown  # the test CV: "Python developer"
    assert "<li style='margin-bottom:3px'>Docker</li>" in shown  # not in the CV: plain text, nothing red


def test_the_card_shows_the_level_and_the_users_skills(window):
    use_settings(config.CV_PATH, skills=["Python", "SQL", "Docker"])
    list_job("c", "Python Developer", "Python and SQL. Pozice je vhodná i pro absolventy.")
    window.load_rows()
    window.table.selectRow(0)
    assert window.facts["level"].text() == "Intern, junior: the ad says «vhodná i pro absolventy»"
    assert window.facts["tags"].text() == "Python · SQL"


def test_only_the_users_jobs_are_in_the_list(window):
    use_settings(config.CV_PATH, skills=["Python", "SQL"])
    list_job("mine", "Junior Python dev", "Python and SQL.")
    list_job("senior", "Senior Python dev", "Python.")
    list_job("java", "Junior Java dev", "Java and SQL.")
    window.load_rows()
    assert titles(window) == ["Junior Python dev"]
    assert window.table.item(0, 0).data(job_cards.BADGE_ROLE) == "Junior" and window.found_tab.text() == "Found · 1"


def test_the_cards_paint_every_kind_of_job(window):
    long = card_row("a", ["Python"], days_ago(0))
    long["title"] = "Junior Python Backend Developer for Payments, Risk and Reporting " * 3
    long["company"] = "Banco Plata, S.A., Institución de Banca Múltiple de la República Dominicana"
    old = card_row("b", [], days_ago(40))  # muted
    no_mark = row("c", 1, days_ago(2))  # a card with no badge
    mid = card_row("d", ["Python"], days_ago(3))
    mid["evaluation"]["badge"] = "Mid"
    mid["company"] = mid["city"] = ""
    show(window, long, old, no_mark, mid)
    delegate = window.table.itemDelegate()
    assert isinstance(delegate, job_cards.JobCardDelegate)
    pixmap = QPixmap(600, job_cards.CARD_HEIGHT)
    states = (QStyle.State_Selected, QStyle.State_MouseOver, QStyle.State_None, QStyle.State_None)
    for i, state in enumerate(states):
        option = QStyleOptionViewItem()
        option.rect = QRect(0, 0, 600, job_cards.CARD_HEIGHT)
        option.font = window.table.font()
        option.state = state
        painter = QPainter(pixmap)
        delegate.paint(painter, option, window.table.model().index(i, 0))  # called here, an error fails the test
        painter.end()


def test_saves_during_one_pass_add_up(window, monkeypatch):
    s = use_settings(config.CV_PATH, skills=["Python", "SQL"])
    window.load_rows()
    window.refresh()  # a pass runs with s
    saving_settings(monkeypatch, replace(s, skills=["Python"]))
    window.settings_button.click()
    assert (window.worker.recount_first, window.worker.skip_fetch) == (True, True)
    assert window.refresh_again and window.status_label.text() == "Settings changed: starting again with them…"
    saving_settings(monkeypatch, replace(s, skills=["Python"], city="Brno"))  # one more save, the same pass
    window.settings_button.click()
    # Against what the pass started with: the skills are still to be counted again, and the search is new
    assert (window.worker.recount_first, window.worker.skip_fetch) == (True, False)

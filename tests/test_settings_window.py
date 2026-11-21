from dataclasses import replace
import weakref

import pytest
from helpers import use_settings
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from job_finder import config, db, settings
from job_finder.cv_window import CvWindow
from job_finder.settings import Settings
from job_finder.settings_window import SettingsDialog, Wizard, first_run


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "jobs.db")
    db.init()


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def cv(tmp_path):
    path = tmp_path / "cv.md"
    path.write_text("Python and Docker developer", encoding="utf-8")
    return path


def add_skill(form, name):
    form.skill_input.setText(name)
    QTest.keyClick(form.skill_input, Qt.Key_Return)


def test_wizard_next_waits_for_required_fields(app, cv):
    wizard = Wizard(Settings())
    assert wizard.step_label.text() == "Step 1 of 3" and wizard.next_button.isEnabled()  # Welcome
    wizard.next_button.click()
    assert wizard.step == 1 and not wizard.next_button.isEnabled()
    wizard.form.set_cv(str(cv))
    assert wizard.form.skill_chips() == ["Python", "Docker"]
    assert wizard.form.main_skill_box.currentText() == "Python" and wizard.next_button.isEnabled()
    wizard.back_button.click()
    assert wizard.step == 0


def test_wizard_reports_unreadable_cv(app, tmp_path):
    wizard = Wizard(Settings())
    wizard.next_button.click()
    wizard.form.set_cv(str(tmp_path / "missing.pdf"))
    assert not wizard.form.cv_error.isHidden() and "not found" in wizard.form.cv_error.text()
    assert not wizard.next_button.isEnabled()


def test_chips_add_remove_and_main_skill(app, cv):
    wizard = Wizard(Settings())
    wizard.next_button.click()
    form = wizard.form
    form.set_cv(str(cv))
    add_skill(form, "SQL")
    add_skill(form, "docker")  # already there in another case: not added
    assert form.skill_chips() == ["Python", "Docker", "SQL"] and form.skill_input.text() == ""
    form.remove_skill("Python")  # it was the main skill: a new guess from the rest
    assert form.main_skill_box.currentText() == "Docker"
    form.main_skill_box.setCurrentText("SQL")
    form.remove_skill("Docker")
    assert form.main_skill_box.currentText() == "SQL"  # the chosen main skill stays
    form.remove_skill("SQL")
    assert form.skill_chips() == [] and not wizard.next_button.isEnabled()


def test_levels_several_and_never_none(app):
    wizard = Wizard(Settings())
    buttons = {button.text(): button for button in wizard.form.level_buttons.buttons()}
    assert list(buttons) == ["Intern", "Junior", "Mid", "Senior", "Lead"]
    assert [name for name, button in buttons.items() if button.isChecked()] == ["Junior"]
    buttons["Intern"].click()
    assert wizard.form.values().levels == ["intern", "junior"]
    buttons["Intern"].click()
    buttons["Junior"].click()  # the last chosen level can't be turned off
    assert wizard.form.values().levels == ["junior"] and buttons["Junior"].isChecked()


def test_wizard_finishes_with_values(app, cv):
    wizard = Wizard(Settings())
    wizard.next_button.click()
    wizard.form.set_cv(str(cv))
    wizard.next_button.click()
    # Junior by default: the last step can be finished at once
    assert wizard.step_label.text() == "Step 3 of 3" and wizard.next_button.text() == "Start search"
    assert wizard.next_button.isEnabled()
    wizard.form.city_box.setCurrentText("Brno")
    wizard.next_button.click()
    assert wizard.result() == QDialog.Accepted
    assert wizard.values() == Settings(cv_path=str(cv), skills=["Python", "Docker"], main_skill="Python",
                                       city="Brno")


def test_first_run_shows_wizard_only_for_missing_settings(app, cv, monkeypatch):
    shown = []

    def closed_early(wizard):
        shown.append(wizard.values())
        return QDialog.Rejected

    monkeypatch.setattr(Wizard, "exec", closed_early)
    assert first_run(cv) is False and settings.load() is None  # nothing saved, the app quits
    assert (shown[0].cv_path, shown[0].skills) == (str(cv), ["Python", "Docker"])  # prefilled from the CV
    db.put_settings({"cv_path": str(cv), "skills": ["Docker"], "city": "Brno", "keywords": ["python"],
                     "english": "B2"})  # saved by the first version
    assert first_run(cv) is False
    assert (shown[1].skills, shown[1].city, shown[1].main_skill) == (["Docker"], "Brno", "Docker")
    done = Settings(cv_path=str(cv), skills=["Docker"], main_skill="Docker")
    monkeypatch.setattr(Wizard, "exec", lambda wizard: QDialog.Accepted)
    monkeypatch.setattr(Wizard, "values", lambda wizard: done)
    assert first_run(cv) is True and replace(settings.load(), cv_stamp="") == done  # + which file was copied
    monkeypatch.setattr(Wizard, "exec", lambda wizard: pytest.fail("the wizard must not show again"))
    assert first_run(cv) is True


def test_settings_still_needed_and_pages(app, cv):
    dialog = SettingsDialog(use_settings(cv))
    assert [dialog.nav.item(i).text() for i in range(dialog.nav.count())] == ["Your CV", "What you're looking for"]
    assert dialog.save_button.isEnabled() and dialog.missing_label.text() == ""
    dialog.form.remove_skill("Python")
    assert not dialog.save_button.isEnabled()
    assert dialog.missing_label.text() == "Still needed: skills, the main skill"
    dialog.nav.setCurrentRow(1)
    assert dialog.pages.currentIndex() == 1


def test_settings_cancel_changes_nothing(app, cv):
    s = use_settings(cv)
    dialog = SettingsDialog(s)
    dialog.form.city_box.setCurrentText("Brno")
    dialog.cancel_button.click()
    assert settings.load() == s


def test_saving_asks_nothing_even_for_a_new_cv(app, cv, monkeypatch, tmp_path):
    use_settings(cv)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: pytest.fail("the list follows in seconds: no question"))
    dialog = SettingsDialog(settings.load())
    add_skill(dialog.form, "SQL")
    dialog.form.main_skill_box.setCurrentText("SQL")
    dialog.form.city_box.setCurrentText("Brno")
    dialog.save_button.click()
    s = settings.load()
    assert (s.skills, s.main_skill, s.city) == (["Python", "SQL"], "SQL", "Brno")
    other = tmp_path / "other.md"
    other.write_text("Python and SQL developer", encoding="utf-8")
    dialog = SettingsDialog(settings.load())
    dialog.form.set_cv(str(other))
    dialog.save_button.click()
    assert settings.load().cv_path == str(other) and settings.cv_text(settings.load()) == "Python and SQL developer"


def test_save_keeps_hidden_thresholds(app, cv):
    dialog = SettingsDialog(use_settings(cv, min_tags=7, stale_days=10, stale_job_days=30))
    add_skill(dialog.form, "SQL")
    dialog.save_button.click()
    s = settings.load()
    assert (s.min_tags, s.stale_days, s.stale_job_days) == (7, 10, 30)
    wizard = Wizard(Settings())
    assert (wizard.values().min_tags, wizard.values().stale_days, wizard.values().stale_job_days) == (1, 14, 21)


def test_picking_a_cv_again_asks_before_replacing_skills(app, cv, tmp_path, monkeypatch):
    dialog = SettingsDialog(use_settings(cv, skills=["Python", "SQL"], main_skill="SQL"))
    other = tmp_path / "new.md"
    other.write_text("Python and Docker", encoding="utf-8")
    asked = []
    monkeypatch.setattr(dialog.form, "confirm_replace_skills", lambda: asked.append("no") or False)
    dialog.form.set_cv(str(other))
    assert asked == ["no"] and dialog.form.skill_chips() == ["Python", "SQL"]
    assert dialog.form.main_skill_box.currentText() == "SQL"
    monkeypatch.setattr(dialog.form, "confirm_replace_skills", lambda: asked.append("yes") or True)
    dialog.form.set_cv(str(other))
    assert dialog.form.skill_chips() == ["Python", "Docker"]
    assert dialog.form.main_skill_box.currentText() == "Python"  # SQL is gone: a new guess
    asked.clear()
    dialog.form.remove_skill("Python")
    add_skill(dialog.form, "Python")  # the chips in the user's own order
    dialog.form.set_cv(str(cv))  # the found skills are the same as the chips: nothing to ask, nothing changes
    assert asked == [] and dialog.form.skill_chips() == ["Docker", "Python"]


def test_typed_names_match_known_ones(app, cv):
    wizard = Wizard(Settings())
    add_skill(wizard.form, "python")
    assert wizard.form.skill_chips() == ["Python"]


def test_settings_flag_a_moved_cv(app, cv):
    s = use_settings(cv, skills=["Python", "SQL"])  # saved skills are kept, not found again
    assert SettingsDialog(s).form.skill_chips() == ["Python", "SQL"]
    cv.unlink()
    dialog = SettingsDialog(s)
    assert not dialog.form.cv_error.isHidden() and not dialog.save_button.isEnabled()
    assert "CV file" in dialog.missing_label.text()
    dialog.cancel_button.click()
    assert dialog.result() == QDialog.Rejected


def test_windows_are_freed_when_closed(app, cv):
    # A window kept alive by its own signal connections outlives the app and crashes Python at exit
    use_settings(cv)
    for make in (lambda: Wizard(settings.load()), lambda: SettingsDialog(settings.load()), CvWindow):
        window = make()
        if hasattr(window, "form"):
            add_skill(window.form, "SQL")  # skill chips connect their buttons too
        ref = weakref.ref(window)
        del window
        assert ref() is None, make


def test_a_gone_cv_file_with_a_copy_still_saves(app, cv):
    s = Settings(cv_path=str(cv), skills=["Python"], main_skill="Python")
    settings.save(settings.store_cv(s, cv.read_text(encoding="utf-8")))
    cv.unlink()
    dialog = SettingsDialog(settings.load())
    assert dialog.save_button.isEnabled()  # the card goes on with the copy
    assert "saved copy" in dialog.form.cv_error.text()


def test_the_chosen_cv_is_copied_when_the_setup_is_saved(app, cv, monkeypatch):
    done = Settings(cv_path=str(cv), skills=["Python"], main_skill="Python")
    monkeypatch.setattr(Wizard, "exec", lambda wizard: QDialog.Accepted)
    monkeypatch.setattr(Wizard, "values", lambda wizard: done)
    assert first_run(cv)
    assert config.CV_COPY.read_text(encoding="utf-8") == "Python and Docker developer"
    assert settings.load().cv_stamp == settings.file_stamp(str(cv))
    cv.write_text("Python, Docker and SQL developer", encoding="utf-8")
    dialog = SettingsDialog(settings.load())
    dialog.save()  # the file was read again when the dialog opened
    assert config.CV_COPY.read_text(encoding="utf-8") == "Python, Docker and SQL developer"


def test_the_wizard_asks_only_what_the_list_needs(app, cv):
    wizard = Wizard(settings.initial(cv))
    assert [name for name, _ in wizard.steps] == ["", "cv", "search"]  # no AI model, no profile
    assert "Engineer I" in wizard.pages.widget(2).findChildren(type(wizard.step_label))[-1].text()  # level names

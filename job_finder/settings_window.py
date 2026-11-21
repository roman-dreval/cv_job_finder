"""The first-run wizard and the Settings window (spec sections 15, 29): the same two pages, as steps or by a side
menu."""
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QProgressBar, QPushButton,
                               QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from job_finder import settings, style
from job_finder.flow_layout import FlowLayout
from job_finder.settings import Settings
from job_finder.window import _label

PAGES = {  # page: title, one-line hint
    "cv": ("Your CV", "The list shows the jobs whose ad names your main skill; the Tags column counts your other "
                      "skills in it."),
    "search": ("What you're looking for", "Where you want to work and at what level: the list shows only the jobs "
                                          "of your levels."),
}
WELCOME = ("Job Finder collects fresh jobs from several sites and lists the ones for you: their ad names your main "
           "skill, like Python, and your level, like Intern or Junior.\n\n"
           "Answer a few questions, it takes about a minute. You can change everything later in Settings.")
# Wizard steps after Welcome: the page and the required fields that keep "Next" disabled until filled
STEPS = [("", ()), ("cv", ("cv_path", "skills", "main_skill")), ("search", ("levels",))]
MISSING_TEXT = {"cv_path": "a CV file", "skills": "skills", "main_skill": "the main skill", "levels": "a level"}


def _text(name: str, text: str) -> QLabel:
    label = _label(name)
    label.setText(text)
    return label


def _row(*widgets, stretch: int | None = None) -> QWidget:
    """Widgets side by side; stretch: the index of the one that takes the free space (none: space at the end)."""
    row = QWidget()
    box = QHBoxLayout(row)
    box.setContentsMargins(0, 0, 0, 0)
    for index, widget in enumerate(widgets):
        box.addWidget(widget, 1 if index == stretch else 0)
    if stretch is None:
        box.addStretch(1)
    return row


def _scroll(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setObjectName("detailsScroll")
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    return scroll


def _buttons_without_enter(dialog: QDialog) -> None:
    # Enter in a text field (adding a skill) must not press "Next" or "Save"
    for button in dialog.findChildren(QPushButton):
        button.setAutoDefault(False)


class SettingsForm(QObject):
    """The settings fields; the wizard shows its pages as steps, the Settings window by a side menu."""
    changed = Signal()  # a field was edited: the dialogs check again what is still missing

    def __init__(self, parent=None):
        super().__init__(parent)
        self.saved = Settings()  # fields the form doesn't show (the thresholds) are kept from here
        self.cv_path = ""
        self.cv_text = ""  # for guessing the main skill
        self.cv_readable = False
        self.cv_input = QLineEdit(readOnly=True, placeholderText="No file chosen")
        self.cv_button = QPushButton("Choose file…")
        self.cv_button.clicked.connect(self.choose_cv)
        self.cv_error = _label("cvError")  # why the chosen file can't be read
        self.cv_error.hide()
        self.file_box = QWidget()  # the error sits in the same grid cell: a hidden row would still leave a gap
        file_layout = QVBoxLayout(self.file_box)
        file_layout.setContentsMargins(0, 0, 0, 0)
        file_layout.addWidget(_row(self.cv_input, self.cv_button, stretch=0))
        file_layout.addWidget(self.cv_error)

        self._skills: list[str] = []
        self.chips_box = QWidget()
        self.chips = FlowLayout(self.chips_box)
        self.skill_input = QLineEdit(placeholderText="+ Add skill")
        self.skill_input.setObjectName("chipInput")
        self.skill_input.setFixedWidth(120)
        self.skill_input.returnPressed.connect(self.add_skill)
        self.main_skill_box = QComboBox()
        self.main_skill_box.setFixedWidth(240)
        self.main_skill_box.currentTextChanged.connect(self.changed)

        self.city_box = QComboBox()
        self.city_box.addItems(settings.CITIES)
        self.city_box.setFixedWidth(240)
        self.remote_check = QCheckBox("Remote is fine")
        self.level_buttons = QButtonGroup(self)
        self.level_buttons.setExclusive(False)  # several levels at once
        last = len(settings.LEVELS) - 1
        for index, level in enumerate(settings.LEVELS):
            button = QPushButton(level.capitalize())
            button.setCheckable(True)
            button.setObjectName("segmentLeft" if index == 0 else "segmentRight" if index == last else "segmentMiddle")
            self.level_buttons.addButton(button, index)
        self.level_buttons.buttonToggled.connect(self._level_toggled)
        level_row = _row(*self.level_buttons.buttons())
        level_row.layout().setSpacing(0)

        self.rows = {  # page: (caption, widget) rows on its grid
            "cv": [("File", self.file_box), ("Skills", self.chips_box), ("Main skill", self.main_skill_box),
                   ("", _text("muted", "Searched for on the remote job sites"))],
            "search": [("City", self.city_box), ("", self.remote_check), ("Level", level_row),
                       ("", _text("muted", "You can pick several. Other names count too: trainee, stáž, absolvent, "
                                           "graduate, entry-level, Engineer I…"))],
        }

    def page(self, name: str) -> QWidget:
        """A page: title, hint and its fields on a grid, so every field lines up."""
        title, hint = PAGES[name]
        page = QWidget()
        page.setObjectName("details")
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(_text("h1", title))
        box.addWidget(_text("muted", hint))
        box.addSpacing(16)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnMinimumWidth(0, 90)
        grid.setColumnStretch(1, 1)
        for row, (caption, widget) in enumerate(self.rows[name]):
            label = _text("metaKey", caption)
            if widget in (self.file_box, self.chips_box):  # may grow: top line
                label.setContentsMargins(0, 7, 0, 0)
                grid.addWidget(label, row, 0, Qt.AlignTop)
            else:
                grid.addWidget(label, row, 0, Qt.AlignVCenter)
            grid.addWidget(widget, row, 1)
        box.addLayout(grid)
        box.addStretch(1)
        return page

    def set_values(self, s: Settings) -> None:
        self.saved = s
        self.cv_path = s.cv_path
        self.cv_input.setText(s.cv_path)
        if s.cv_path:
            self._read_cv()  # a moved or deleted file shows its error right away
        self._set_skills(s.skills, s.main_skill)  # the saved skills, not the ones found in the CV again
        self.city_box.setCurrentText(s.city)
        self.remote_check.setChecked(s.remote)
        self.level_buttons.blockSignals(True)
        for index, level in enumerate(settings.LEVELS):
            self.level_buttons.button(index).setChecked(level in s.levels)
        self.level_buttons.blockSignals(False)
        self.changed.emit()

    def values(self) -> Settings:
        return replace(self.saved, cv_path=self.cv_path, skills=self.skill_chips(),
                       main_skill=self.main_skill_box.currentText(),
                       city=self.city_box.currentText(), remote=self.remote_check.isChecked(),
                       levels=[level for index, level in enumerate(settings.LEVELS)
                               if self.level_buttons.button(index).isChecked()])

    def missing(self) -> list[str]:
        """Required fields still empty; a CV file that can't be read counts as not chosen."""
        empty = settings.missing(self.values())
        if self.cv_path and not self.cv_readable:
            empty.insert(0, "cv_path")
        return empty

    # Your CV

    def choose_cv(self) -> None:
        start = str(Path(self.cv_path).parent) if self.cv_path else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self.cv_button.window(), "Choose your CV", start,
                                              "CV (*.md *.txt *.pdf)")
        if path:
            self.set_cv(path)

    def set_cv(self, path: str) -> None:
        """A newly chosen CV: read it and offer the skills found in it (asks first if there are skills already)."""
        self.cv_path = path
        self.cv_input.setText(path)
        if self._read_cv():
            found = settings.detect_skills(self.cv_text)
            # Edited skills are not thrown away silently, e.g. when a moved CV is picked again
            if found and set(found) != set(self._skills) and (not self._skills or self.confirm_replace_skills()):
                self._set_skills(found, self.main_skill_box.currentText())
        self.changed.emit()

    def _read_cv(self) -> bool:
        """Read the chosen file; the saved file that can't be read any more falls back to the app's copy of it."""
        try:
            self.cv_text = settings.read_cv_text(self.cv_path)
        except settings.CvError as error:
            copy = settings.saved_copy() if self.cv_path == self.saved.cv_path else ""
            if copy:
                self.cv_text = copy
                self.cv_error.setText(f"Can't read this file ({error}): the saved copy is used. Pick the file "
                                      "again to update it.")
                self.cv_error.show()
                self.cv_readable = True
                return False  # not a new file: the skills stay
            self.cv_error.setText(f"Can't read this file: {error}")
            self.cv_error.show()
            self.cv_readable = False
            return False
        self.cv_error.hide()
        self.cv_readable = True
        return True

    def with_cv_copy(self, s: Settings) -> Settings:
        """The settings to save, with the CV's text copied for the card (spec section 20.5)."""
        return settings.store_cv(s, self.cv_text) if self.cv_readable and self.cv_text.strip() else s

    def skill_chips(self) -> list[str]:
        return list(self._skills)

    def confirm_replace_skills(self) -> bool:
        answer = QMessageBox.question(self.cv_button.window(), "Skills",
                                      "Replace your skills with the ones found in the new file?",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def missing_text(self) -> str:
        """What is still needed, in words."""
        parts = [MISSING_TEXT[name] for name in self.missing()]
        return "Still needed: " + ", ".join(parts) if parts else ""

    def add_skill(self) -> None:
        name = settings.skill_name(self.skill_input.text())
        self.skill_input.clear()
        if name and name.lower() not in (skill.lower() for skill in self._skills):
            self._set_skills([*self._skills, name], self.main_skill_box.currentText())
            self.changed.emit()

    def remove_skill(self, name: str, _checked: bool = False) -> None:
        self._set_skills([skill for skill in self._skills if skill != name], self.main_skill_box.currentText())
        self.changed.emit()

    def _set_skills(self, names: list[str], main: str) -> None:
        """Show the skills as chips and offer them as the main skill: keep main if it is still there, else guess."""
        self._skills = list(names)
        while self.chips.count():
            widget = self.chips.takeAt(0).widget()
            if widget is not self.skill_input:
                widget.hide()
                widget.deleteLater()  # not right away: the chip's own button may be the one clicked
        for name in self._skills:
            self.chips.addWidget(self._chip(name))
        self.chips.addWidget(self.skill_input)
        self.main_skill_box.blockSignals(True)
        self.main_skill_box.clear()
        self.main_skill_box.addItems(self._skills)
        self.main_skill_box.setCurrentText(main if main in self._skills
                                           else settings.guess_main_skill(self._skills, self.cv_text))
        self.main_skill_box.blockSignals(False)

    def _chip(self, name: str) -> QFrame:
        chip = QFrame()
        chip.setObjectName("chip")
        box = QHBoxLayout(chip)
        box.setContentsMargins(10, 2, 2, 2)
        box.setSpacing(0)
        box.addWidget(QLabel(name))
        remove = QToolButton()
        remove.setText("×")
        remove.setObjectName("chipX")
        remove.setToolTip(f"Remove {name}")
        remove.clicked.connect(partial(self.remove_skill, name))
        box.addWidget(remove)
        return chip

    # What you're looking for

    def _level_toggled(self, button: QPushButton, checked: bool) -> None:
        if not checked and not any(b.isChecked() for b in self.level_buttons.buttons()):
            button.setChecked(True)  # at least one level stays chosen
            return
        self.changed.emit()

class Wizard(QDialog):
    """First run: Welcome, Your CV, What you're looking for; one column with a progress bar."""

    def __init__(self, s: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Job Finder — setup")
        self.setStyleSheet(style.STYLESHEET)
        self.resize(660, 600)
        self.step = 0
        self.steps = STEPS
        self.form = SettingsForm(self)
        self.step_label = _label("muted")
        self.bar = QProgressBar()
        self.bar.setRange(0, len(self.steps))
        self.bar.setTextVisible(False)
        welcome = QWidget()
        welcome.setObjectName("details")
        welcome_box = QVBoxLayout(welcome)
        welcome_box.setContentsMargins(0, 0, 0, 0)
        welcome_box.setSpacing(10)
        welcome_box.addWidget(_text("h1", "Welcome to Job Finder"))
        welcome_box.addWidget(_text("muted", WELCOME))
        welcome_box.addStretch(1)
        self.pages = QStackedWidget()
        self.pages.setObjectName("details")
        self.pages.addWidget(welcome)
        for name, _ in STEPS[1:]:
            self.pages.addWidget(self.form.page(name))
        self.back_button = QPushButton("Back")
        self.back_button.clicked.connect(self.go_back)
        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("primary")
        self.next_button.clicked.connect(self.go_next)
        buttons = QHBoxLayout()
        buttons.addWidget(self.back_button)
        buttons.addStretch(1)
        buttons.addWidget(self.next_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 28, 20)
        layout.setSpacing(12)
        layout.addWidget(self.step_label)
        layout.addWidget(self.bar)
        layout.addSpacing(6)
        layout.addWidget(_scroll(self.pages), 1)
        layout.addLayout(buttons)
        _buttons_without_enter(self)

        self.form.changed.connect(self.update_buttons)
        self.form.set_values(s)
        self.show_step(0)

    def show_step(self, step: int) -> None:
        self.step = step
        last = step == len(self.steps) - 1
        self.pages.setCurrentIndex(step)
        self.step_label.setText(f"Step {step + 1} of {len(self.steps)}")
        self.bar.setValue(step + 1)
        self.back_button.setVisible(step > 0)
        self.next_button.setText("Start search" if last else "Next")
        self.update_buttons()

    def update_buttons(self) -> None:
        self.next_button.setEnabled(not set(self.steps[self.step][1]) & set(self.form.missing()))

    def go_back(self) -> None:
        self.show_step(self.step - 1)

    def go_next(self) -> None:
        if self.step == len(self.steps) - 1:
            self.accept()
        else:
            self.show_step(self.step + 1)

    def values(self) -> Settings:
        return self.form.values()


class SettingsDialog(QDialog):
    """Settings: a side menu with the two pages."""

    def __init__(self, s: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setStyleSheet(style.STYLESHEET)
        self.resize(780, 560)
        self.saved = s
        self.form = SettingsForm(self)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(210)
        self.pages = QStackedWidget()
        self.pages.setObjectName("details")
        for name, (title, _) in PAGES.items():
            self.nav.addItem(title)
            self.pages.addWidget(self.form.page(name))
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

        self.missing_label = _label("muted")  # "Still needed: …" while Save is disabled
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton("Save")
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save)
        buttons = QHBoxLayout()
        buttons.addWidget(self.missing_label, 1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)

        right = QVBoxLayout()
        right.setContentsMargins(28, 22, 20, 16)
        right.setSpacing(12)
        right.addWidget(_scroll(self.pages), 1)
        right.addLayout(buttons)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.nav)
        layout.addLayout(right, 1)
        _buttons_without_enter(self)

        self.form.changed.connect(self.update_buttons)
        self.form.set_values(s)

    def update_buttons(self) -> None:
        missing = self.form.missing()
        self.save_button.setEnabled(not missing)
        self.missing_label.setText(self.form.missing_text())

    def save(self) -> None:
        """The main window counts the cards again with these settings (spec section 29)."""
        settings.save(self.form.with_cv_copy(self.form.values()))
        self.accept()


def first_run(cv: Path) -> bool:
    """Show the wizard when settings are missing or incomplete; False if it was closed before the end."""
    saved = settings.load()
    if saved is not None and not settings.missing(saved):
        return True
    wizard = Wizard(saved or settings.initial(cv))
    if wizard.exec() != QDialog.Accepted:
        return False
    settings.save(wizard.form.with_cv_copy(wizard.values()))
    return True

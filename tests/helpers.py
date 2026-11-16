"""Shared test helpers: filled-in settings saved to the temporary test database, a PDF CV."""
from dataclasses import replace
from pathlib import Path

from PySide6.QtGui import QPainter, QPdfWriter

from job_finder import settings
from job_finder.settings import Settings


def use_settings(cv: Path, text: str = "Python developer", **overrides) -> Settings:
    """Write the CV file if it is missing, save complete settings pointing at it and return them."""
    if not cv.exists():
        cv.write_text(text, encoding="utf-8")
    s = replace(Settings(cv_path=str(cv), skills=["Python"], main_skill="Python", languages={"English": "B2"},
                         education="studying", experience="none", areas=["Backend"]), **overrides)
    settings.save(s)
    return s


def write_pdf(path: Path, text: str) -> None:
    """A one-page PDF with the text (needs a QApplication)."""
    writer = QPdfWriter(str(path))
    painter = QPainter(writer)
    painter.drawText(100, 100, text)
    painter.end()


AD_TEXT = "Python. German B2."  # a job description model_answer's quotes are taken from


def model_answer(german: bool = False, **overrides) -> dict:
    """What the model reads out of a job whose description is AD_TEXT (every quote is taken from it), for a profile
    like use_settings's (Backend, junior, English B2, the CV "Python developer"): Backend work that requires Python.
    german: the ad also requires German B2, which the profile doesn't have, so the job gets a mark (spec section
    28.3)."""
    answer = {"work": {"about": "A job.", "quote": "Python", "types": ["Backend"]},
              "languages": [{"language": "German", "quote": "German B2", "level": "B2", "required": True}] * german,
              "conditions": [], "must_have": [{"skill": "Python", "quote": "Python"}], "nice_to_have": []}
    return {**answer, **overrides}

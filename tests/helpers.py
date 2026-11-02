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


def model_answer(score: int) -> dict:
    """The model's answer about a job that the program turns into this score (spec section 27.3), for a profile like
    use_settings's (Backend, junior, English B2, the CV "Python developer"): skills without technologies, so only
    the quote "Python" must be in the job's title or description; the program finds "developer N" in the CV and not
    "missing N". A Maybe asks for German, quoting "German B2" (in AD_TEXT)."""
    def skills(yes, no):
        return [{"skill": f"developer {i}" if i < yes else f"missing {i}", "quote": "Python"} for i in range(yes + no)]

    german = [{"language": "German", "quote": "German B2", "level": "B2", "required": True}]
    answer = {"work": {"about": "A job.", "quote": "Python", "types": ["Backend"]}, "languages": [],
              "conditions": [], "must_have": skills(3, 0), "nice_to_have": []}
    # The same score also when the title adds one more must-have the CV has ("Python dev": spec section 23)
    shapes = {10: dict(), 9: dict(must_have=skills(3, 1)), 8: dict(must_have=skills(1, 3)),
              7: dict(must_have=skills(0, 6)), 6: dict(languages=german), 5: dict(must_have=skills(0, 4), languages=german),
              2: dict(work={"about": "Teaches Python to children.", "quote": "Python", "types": ["Teaching"]})}
    return {**answer, **shapes[score]}

"""Background refresh: download the jobs → the program picks the user's ones for the list (spec sections 3, 29)."""
import logging
import threading

from PySide6.QtCore import QObject, Signal

from job_finder import config, db, grounding, settings, sources
from job_finder.settings import Settings

log = logging.getLogger(__name__)


def scoring_key() -> str:
    """What every job's card is counted with: the app's version. A new version counts every card again: it takes
    seconds, and the rules of the list may have changed."""
    return f"cards {config.VERSION}"


def read_cv(s: Settings | None) -> tuple[str, str] | None:
    """CV text (from the app's copy) and the key of the cards, or None without settings or when it can't be read."""
    if s is None:
        return None
    try:
        text = settings.cv_text(s)
    except settings.CvError:
        return None
    return text, scoring_key()


def recount(s: Settings) -> int:
    """Count every job's card again with these settings (after Save in Settings): seconds, no download. Returns how
    many."""
    key = scoring_key()
    new = [(job.url, grounding.card(job, s)) for job, _ in db.scored_jobs(key)]
    db.save_evaluations(new, key)
    return len(new)


def listed_summary(s: Settings) -> str:
    """"N jobs for you": the list's length."""
    count = len(db.list_jobs(scoring_key(), s.min_tags))
    return f"{count} {'job' if count == 1 else 'jobs'} for you"


def _join(summary: str, notes: list[str]) -> str:
    return "; ".join([summary, *notes])


class Worker(QObject):
    status = Signal(str)
    listed = Signal(object)  # urls of the jobs just put into the list ([]: the cards were counted again)
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.cancelled = False  # the settings were saved during the pass: it stops after the download
        # Asked for by the window after Save in Settings, each for the next pass only
        self.recount_first = False  # the levels or the skills changed: every card is counted again first
        self.skip_fetch = False  # the search is the same: nothing new to download

    def start(self) -> None:
        self.cancelled = False
        # daemon: the window closes right away without waiting for a download
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self) -> None:
        """Stop the running pass after its download (Save in Settings)."""
        self.cancelled = True

    def _run(self) -> None:
        try:
            message = self._refresh()
            log.info(message)
            self.status.emit(message)
        except Exception:
            log.exception("Update crashed")
            self.status.emit("Update failed, see job_finder.log")
        finally:
            self.finished.emit()

    def _refresh(self) -> str:
        """One refresh. Returns the final status line."""
        s = settings.load()
        if s is None or settings.missing(s):
            return "Finish the setup in Settings first"
        recount_first, skip_fetch = self.recount_first, self.skip_fetch
        self.recount_first = self.skip_fetch = False
        if recount_first:  # first, so the list follows the new settings before the download
            self.status.emit("Applying the new settings…")
            recount(s)
            self.listed.emit([])  # the window re-reads the list
        notes = []
        if not skip_fetch:
            self.status.emit("Loading jobs…")
            fetched, errors = sources.fetch_all(s)
            for name, jobs in fetched.items():
                # Remote turned off: the remote-only sites weren't asked, their jobs aren't "no longer listed"
                db.save_jobs(name, jobs, fetched=s.remote or name not in sources.REMOTE_ONLY)
            log.info("Loaded: %s", {name: len(jobs) for name, jobs in fetched.items()})
            notes = [f"{name}: error ({error})" for name, error in errors.items()]
        try:
            s, cv_note = settings.sync_cv(s)  # the card colours the CV's technologies: an edited file is copied again
        except settings.CvError as error:
            cv_note = f"can't read your CV ({error})"
        if cv_note:
            notes.append(cv_note)
        if self.cancelled:
            return _join("Stopped: the settings changed, starting again", notes)
        self._sort(s)
        return _join(f"Done: {listed_summary(s)}", notes)

    def _sort(self, s: Settings) -> None:
        """Give every job without a card of this version its card (spec section 29). A job that isn't for the user is
        saved too, not to be looked at again on every pass."""
        key = scoring_key()
        new = [(job.url, grounding.card(job, s)) for job in db.pending_jobs(key, config.GONE_DAYS)]
        if not new:
            return
        db.save_evaluations(new, key)
        log.info("Sorted: %d", len(new))
        self.listed.emit([url for url, card in new if card["score"] >= s.min_tags])

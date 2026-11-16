"""Background refresh: fetch → the program sorts every new job → the model reads the listed ones (spec sections 3,
28.4)."""
import hashlib
import logging
import threading
from datetime import date

from PySide6.QtCore import QObject, Signal

from job_finder import busy, config, db, freshness, grounding, levels, llm, lmstudio, settings, sources
from job_finder.settings import Settings

log = logging.getLogger(__name__)
UNREAD = ":unread"  # ends the key of a job the program has sorted and the model hasn't read yet


def scoring_key(s: Settings) -> str:
    """SHA-256 of the rules and the model: if either changes, what the model read earlier is outdated. Not the CV:
    the model reads only the ad, the program compares it with the CV (spec section 23)."""
    return hashlib.sha256(llm.fingerprint(s).encode("utf-8")).hexdigest()


def list_keys(key: str) -> tuple[str, str]:
    """The keys of the jobs in the list: read by the model under the current rules, or only sorted by the program."""
    return key, key + UNREAD


def read_cv(s: Settings | None) -> tuple[str, str] | None:
    """CV text (from the app's copy) and the evaluation key, or None without settings or when it can't be read."""
    if s is None:
        return None
    try:
        text = settings.cv_text(s)
    except settings.CvError:
        return None
    return text, scoring_key(s)


def recount(s: Settings) -> int:
    """Give every job of the current rules its place and marks again, without the model (spec sections 21.4, 23,
    28): after Settings change or a new CV. What the model read is kept and used again; a job it hasn't read stays
    unread. Scores of older versions stay as they are. Returns how many."""
    cv = read_cv(s)
    if cv is None:
        return 0
    total = 0
    for key in list_keys(cv[1]):
        new = [(job.url, grounding.verdict(evaluation.get("extraction"), job, cv[0], s))
               for job, evaluation in db.scored_jobs(key)
               if isinstance(evaluation.get("extraction"), dict) or evaluation.get("read") is False]
        db.save_evaluations(new, key)
        total += len(new)
    return total


def too_old(job: sources.Job, today: date) -> bool:
    """Older than OLD_JOB_DAYS by the site's date: not worth the model's time. A job without a date is read."""
    age = freshness.age_days(job.published, today)
    return age is not None and age > config.OLD_JOB_DAYS


def listed_summary(key: str, s: Settings) -> str:
    """"N jobs in your list, the AI has read M": the groups the list shows by default."""
    rows = [row for row in db.list_jobs(list_keys(key), s.min_tags) if row["evaluation"].get("group") != levels.OTHER]
    read = sum(1 for row in rows if row["evaluation"].get("read"))
    return f"{len(rows)} {'job' if len(rows) == 1 else 'jobs'} in your list, the AI has read {read}"


def _join(summary: str, notes: list[str]) -> str:
    return "; ".join([summary, *notes])


class Worker(QObject):
    status = Signal(str)
    progress = Signal(int, int)  # read, total
    listed = Signal(object)      # urls of the jobs the program has just put into the list
    evaluated = Signal(object)   # a row like db.make_row: a job the model has just read
    finished = Signal()

    pause_check = staticmethod(busy.windows_busy)  # a full-screen game: stop reading, it needs the graphics card

    def __init__(self):
        super().__init__()
        self.model_loaded = False
        self.paused = False  # the last pass stopped for a full-screen app; the window tries again later
        self.model_missing = False  # the last pass had ads to read but no LM Studio or model: the window offers it
        self.manual = False  # started by the user (the button, Start search, Save in Settings): a big pass runs too
        self.waiting = 0  # ads of a big pass that waits for the user (the window offers "Read the ads")
        self.cancelled = False  # the settings were saved during the pass: it stops after the current job
        # Asked for by the window after Save in Settings, each for the next pass only
        self.recount_first = False  # the profile changed: every card is counted again before anything else
        self.skip_fetch = False  # the search is the same: nothing new to download

    def start(self, manual: bool = False) -> None:
        self.manual, self.cancelled = manual, False
        # daemon: the window closes right away without waiting for the current model request
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self) -> None:
        """Stop the running pass after the ad it is reading (Save in Settings)."""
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
        self.paused = self.model_missing = False
        self.waiting = 0
        s = settings.load()
        if s is None or settings.missing(s):
            return "Finish the setup in Settings first"
        recount_first, skip_fetch = self.recount_first, self.skip_fetch
        self.recount_first = self.skip_fetch = False
        if recount_first:
            # Counting every card again takes seconds: here, not in the window, and first, so the list follows the
            # new settings before the download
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
            s, cv_note = settings.sync_cv(s)  # an edited CV file is copied again; a gone one leaves the copy
            cv_text = settings.cv_text(s)
        except settings.CvError as error:
            return _join(f"Can't read your CV: {error}. Check it in Settings", notes)
        if cv_note:
            notes.append(cv_note)
        if cv_note == settings.CV_CHANGED:
            recount(s)  # what the model read in the ads stays: only the cards follow the new CV
        key = scoring_key(s)
        if not s.skills:
            return _join("No skills in Settings: nothing to look for", notes)
        self._sort(key, cv_text, s)
        todo = self._to_read(key, s, date.today())
        log.info("To read: %d", len(todo))

        if todo and not lmstudio.everything_ready(llm.model_name(s)):
            # Loading a model that isn't there only gives a long error from LM Studio. The list is there without it
            self.model_missing = True
            if not lmstudio.lms_installed():
                return _join("LM Studio isn't installed: click Get AI model", notes)
            if lmstudio.downloading:
                return _join("Downloading the AI model: the ads will be read when it has finished", notes)
            return _join("The AI model isn't downloaded yet: click Get AI model", notes)
        if self.cancelled:
            return _join("Stopped: the settings changed, starting again", notes)
        if len(todo) > config.BIG_PASS_JOBS and not self.manual:  # e.g. after an update: not without the user
            self.waiting = len(todo)
            minutes = max(1, round(len(todo) * config.SECONDS_PER_JOB / 60))
            return _join(f"{len(todo)} ads for the AI to read (about {minutes} min): click Read the ads", notes)
        if todo:
            self.status.emit("Starting LM Studio…")
            self.model_loaded = True
            try:
                llm.prepare(llm.model_name(s))
                failed = self._read(todo, cv_text, key, s)
                if failed:
                    notes.append(f"failed to read: {failed}")
            except Exception as error:
                log.exception("LM Studio unavailable")
                notes.append(f"LM Studio: {error}")
            finally:
                llm.release()
                self.model_loaded = False

        if self.cancelled:
            return _join("Stopped: the settings changed, starting again", notes)
        if self.paused:
            return _join("Paused while a full-screen app runs; the rest will be read later", notes)
        return _join(f"Done: {listed_summary(key, s)}", notes)

    def _sort(self, key: str, cv_text: str, s: Settings) -> None:
        """Give every job not sorted under the current rules its group and tags (spec section 28.4). The program
        does it alone, so the list is whole right after the download; a job with no tag is saved too, not to be
        looked at again on every pass."""
        new = [(job.url, grounding.verdict(None, job, cv_text, s))
               for job in db.pending_jobs(list_keys(key), config.GONE_DAYS)]
        if not new:
            return
        db.save_evaluations(new, key + UNREAD)
        log.info("Sorted: %d", len(new))
        self.listed.emit([url for url, evaluation in new if evaluation["score"] >= s.min_tags])

    def _to_read(self, key: str, s: Settings, today: date) -> list[sources.Job]:
        """The ads for the model: the jobs the list shows (a tag or more, not the group of other levels) that are
        not too old, from the top of the list down."""
        waiting = [(evaluation, job) for job, evaluation in db.unread_jobs(key + UNREAD)
                   if evaluation.get("group") != levels.OTHER and evaluation.get("score", 0) >= s.min_tags
                   and not too_old(job, today)]
        waiting.sort(key=lambda pair: (pair[0].get("rank", 0), pair[0].get("score", 0), pair[1].published),
                     reverse=True)
        return [job for _, job in waiting]

    def _read(self, todo: list[sources.Job], cv_text: str, key: str, s: Settings) -> int:
        """The model reads the ads one by one and copies their facts out; the program turns them into marks. Returns
        the number of ads it failed to read."""
        failed = 0
        rules = llm.render_rules(s)
        self.progress.emit(0, len(todo))
        for done, job in enumerate(todo, 1):
            if self.cancelled:
                break
            if self.pause_check():
                self.paused = True
                break
            try:
                answer = llm.evaluate(job, rules)
                # The card follows the settings saved now, also when Settings were saved during the pass
                evaluation = grounding.verdict(answer, job, cv_text, settings.load() or s)
            except llm.ModelLost:
                raise  # nothing left to read with: stop the whole pass
            except Exception:
                log.exception("Failed to read %s", job.url)
                failed += 1
            else:
                db.save_evaluation(job.url, evaluation, key)
                self.evaluated.emit(db.make_row(job, evaluation, db.first_seen(job.url)))
            self.progress.emit(done, len(todo))
        return failed

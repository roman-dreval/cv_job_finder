"""The truth set (spec section 27.6): the author's own answers to real ads, and how many of them the scoring gives
too. Run with the installed app's data, the app closed (one model fits the graphics card):
    JOB_FINDER_DATA="$LOCALAPPDATA/Job Finder" python -m job_finder.truth truth/ads.json [--saved truth/answers.json]
"""
import json
import sys
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Callable

from job_finder import grounding, llm, settings
from job_finder.sources import Job

JOB_FIELDS = [field.name for field in fields(Job)]


def answer(score: int) -> str:
    """The author's answer a score stands for: Apply 7–10, Maybe 5–6, Not for you below (spec section 27.3)."""
    return "yes" if score >= 7 else "maybe" if score >= 5 else "no"


@dataclass
class TruthAd:
    job: Job
    label: str  # the author's answer: "yes", "maybe" or "no"


def load(path: Path) -> list[TruthAd]:
    """The labelled ads: each job as the app stored it when the author labelled it, with his answer."""
    return [TruthAd(Job(**{name: entry.get(name) or "" for name in JOB_FIELDS}), entry["label"])
            for entry in json.loads(Path(path).read_text(encoding="utf-8"))]


def check(ads: list[TruthAd], read: Callable[[Job], dict], judge: Callable[[dict, Job], dict]) -> dict:
    """How many ads get the author's answer: read gives the model's answer, judge the program's verdict on it."""
    misses = []
    for ad in ads:
        result = judge(read(ad.job), ad.job)
        got = answer(result["score"])
        if got != ad.label:
            misses.append((ad.job.title, ad.label, got, result.get("reason", "")))
    return {"matched": len(ads) - len(misses), "total": len(ads), "misses": misses}


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Czech titles on a cp1251 console: "?" instead of a crash
    ads_path = Path(argv[0])
    saved = Path(argv[argv.index("--saved") + 1]) if "--saved" in argv else None
    s = settings.load()
    if s is None:
        print("No settings: run the app's setup first, or point JOB_FINDER_DATA at the installed app's data")
        return 1
    cv = settings.cv_text(s)
    ads = load(ads_path)
    answers_path = saved or ads_path.parent / "answers.json"
    answers = json.loads(answers_path.read_text(encoding="utf-8")) if answers_path.exists() else {}

    def read(job: Job) -> dict:
        if saved is None:  # a fresh answer of the model, kept after each ad: a long run can be judged again
            answers[job.url] = llm.evaluate(job, llm.render_rules(s))
            answers_path.write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"read {len(answers)}: {job.title[:60]}", flush=True)
        return answers[job.url]

    if saved is None:
        llm.prepare(llm.model_name(s))
    try:
        report = check(ads, read, lambda answer_, job: grounding.verdict(answer_, job, cv, s))
    finally:
        if saved is None:
            llm.release()
    print(f"{report['matched']} of {report['total']} match the author")
    for title, label, got, reason in report["misses"]:
        print(f"  author {label:5} · got {got:5} · {title[:50]} · {reason[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

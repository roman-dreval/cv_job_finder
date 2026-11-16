"""The truth set (spec sections 27.6, 28): the author's own answers to real ads, and how well the order of the list
agrees with them. The order comes from the program alone, so the model isn't needed. Run with the installed app's
data:
    JOB_FINDER_DATA="$LOCALAPPDATA/Job Finder" python -m job_finder.truth truth/ads.json truth/ads2.json
"""
import json
import sys
from dataclasses import dataclass, fields
from itertools import product
from pathlib import Path
from typing import Callable

from job_finder import grounding, settings
from job_finder.sources import Job

JOB_FIELDS = [field.name for field in fields(Job)]
ORDER = {"yes": 2, "maybe": 1, "no": 0}  # the author's answers, the best first


@dataclass
class TruthAd:
    job: Job
    label: str  # the author's answer: "yes", "maybe" or "no"


def load(path: Path) -> list[TruthAd]:
    """The labelled ads: each job as the app stored it when the author labelled it, with his answer."""
    return [TruthAd(Job(**{name: entry.get(name) or "" for name in JOB_FIELDS}), entry["label"])
            for entry in json.loads(Path(path).read_text(encoding="utf-8"))]


def agreement(ads: list[TruthAd], place: Callable[[Job], tuple]) -> float:
    """Of the pairs of ads the author answered differently, the share the list puts the same way round: the one he
    liked more stands higher (a tie counts half). 1.0 = every pair, 0.5 = like a coin."""
    places = [(ORDER[ad.label], place(ad.job)) for ad in ads]
    good = pairs = 0
    for (liked, high), (other, low) in product(places, places):
        if liked > other:
            pairs += 1
            good += 1 if high > low else 0.5 if high == low else 0
    return good / pairs if pairs else 0.0


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Czech titles on a cp1251 console: "?" instead of a crash
    s = settings.load()
    if s is None:
        print("No settings: run the app's setup first, or point JOB_FINDER_DATA at the installed app's data")
        return 1
    cv = settings.cv_text(s)
    ads = [ad for path in argv for ad in load(Path(path))]

    def place(job: Job) -> tuple:
        result = grounding.verdict(None, job, cv, s)
        return result["rank"], result["score"]

    share = agreement(ads, place)
    print(f"The list's order agrees with the author on {share:.2f} of the pairs ({len(ads)} ads; 0.50 = a coin)")
    for ad in sorted(ads, key=lambda ad: place(ad.job), reverse=True):
        result = grounding.verdict(None, ad.job, cv, s)
        print(f"  {ad.label:5} · {result['verdict']:15} · {result['score']:2} tags · {ad.job.title[:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

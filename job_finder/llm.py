"""The only place that calls the model. To switch to the Claude API, it is enough to rewrite
prepare / evaluate / release: prepare and release become empty, evaluate calls the API."""
import json
import logging
import re
import subprocess
import tempfile
import time

import requests

from job_finder import config, hardware
from job_finder.settings import AREAS, Settings
from job_finder.sources import Job

log = logging.getLogger(__name__)

# The kinds of work the model chooses from: the profile's areas, IT outside them, and work outside IT
NOT_IT = ["Teaching", "Consulting / finance", "Sales / marketing / customer service", "Other non-IT"]
TYPES = [*AREAS, "Other IT", *NOT_IT]
KINDS = ["experience", "seniority", "education", "workplace", "pay", "citizenship", "hours"]


def _quoted(**fields) -> dict:
    return {"type": "object", "properties": {**fields}, "required": list(fields), "additionalProperties": False}


_TEXT = {"type": "string"}
_SKILLS = {"type": "array", "maxItems": 8, "items": _quoted(skill=_TEXT, quote=_TEXT)}
# The model copies the ad's words for every fact, before what it makes of them (spec section 27.1): the program
# checks the quotes and decides (grounding.verdict)
SCHEMA = {
    "type": "object",
    "properties": {
        "work": _quoted(about=_TEXT, quote=_TEXT, types={"type": "array", "minItems": 1, "maxItems": 2,
                                                         "items": {"type": "string", "enum": TYPES}}),
        "languages": {"type": "array", "items": _quoted(
            language=_TEXT, quote=_TEXT,
            level={"type": "string", "enum": ["A1", "A2", "B1", "B2", "C1", "C2", "native", "not stated"]},
            required={"type": "boolean"})},
        "conditions": {"type": "array", "items": _quoted(kind={"type": "string", "enum": KINDS}, quote=_TEXT)},
        "must_have": _SKILLS,
        "nice_to_have": _SKILLS,
    },
    "required": ["work", "languages", "conditions", "must_have", "nice_to_have"],
    "additionalProperties": False,
}

RULES = """You read one job ad and copy its facts out of it. You don't see the candidate: a program compares the facts
with the candidate later. Answer with a JSON object.

work - what the person will do:
- about: one sentence in English, what the person will do day to day;
- quote: the ad's own sentence that says it, copied exactly;
- types: one or two of these, the main one first:
  {areas}: IT work of that kind;
  "Other IT": IT work none of those fit, e.g. an IT analyst who writes specifications, an implementation specialist;
  "Teaching": teaching or tutoring people, coding lessons included;
  "Consulting / finance": advising client companies on finance, risk, accounting, audit or strategy, also when the
  work uses data, statistics or models: then it comes first; a consultant who does IT work for clients (security
  testing, cloud, software, data engineering) does IT work, and its kind comes first;
  "Sales / marketing / customer service": selling, marketing, recruiting, or customer care that isn't technical support;
  "Other non-IT": any other job outside IT.

languages - every spoken language the ad names for the candidate:
- language: its English name;
- quote: the ad's words about it, copied exactly, e.g. "Výbornou znalost českého jazyka" or "English B2";
- level: what those words mean: A1, A2, B1, B2, C1, C2, native, or "not stated" if they don't say;
- required: false if the ad only welcomes it ("a plus", "výhodou", "nice to have").

conditions - every other condition the ad sets on the candidate, each with its kind and the ad's words copied exactly
in quote: experience (years or kind of previous work), seniority (intern, junior, medior, senior...), education
(degree, field, study year), workplace (office, hybrid or remote, the city or country), pay (salary, unpaid),
citizenship (or a work permit), hours (full-time, part-time, shifts).

must_have - the skills and technologies the ad requires, at most 8, the core of the role first; nice_to_have - the
ones it only welcomes, at most 8. Each: skill, in a few words as the ad names it, and quote, the ad's words copied
exactly. Not duties, not what the company uses, not soft skills, languages, years or degrees.

Every quote is copied exactly as the ad writes it, in the ad's language: a few words up to one sentence, never
translated. Write everything else in English, as plain text.
""".replace("{areas}", ", ".join(f'"{area}"' for area in AREAS))


def render_rules(s: Settings) -> str:
    """The rules for the model: the same for everyone, the profile and the CV are the program's part (spec sections
    21.2, 23)."""
    return RULES


def fingerprint(s: Settings) -> str:
    """What determines the model's facts about an ad: if it changes, earlier scores are outdated."""
    return f"{model_name(s)}\n{render_rules(s)}"


def model_name(s: Settings) -> str:
    """The model that scores: from the settings, or the one that fits this computer's graphics card."""
    return s.model or hardware.default_model()


class ModelLost(RuntimeError):
    """The answer came from another model: ours was unloaded from LM Studio mid-run (e.g. from its chat)."""


def clean_output(text: str) -> str:
    """LM Studio's console output for a status line: no colour codes, the last 300 characters."""
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text).strip()[-300:]


def _lms(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(config.LMS_EXE), *args], stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=timeout,
        creationflags=subprocess.CREATE_NO_WINDOW,  # no flashing console windows
    )


def _server_up() -> bool:
    try:
        requests.get(f"{config.LM_URL}/models", timeout=2).raise_for_status()
        return True
    except requests.RequestException:
        return False


def downloaded_models() -> set[str]:
    """The keys of the models downloaded in LM Studio; empty if it can't tell. The output goes to a temporary file,
    not a pipe: lms may start LM Studio's background service, which would inherit a pipe and keep the call waiting
    forever, even past the timeout."""
    try:
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as out:
            subprocess.run([str(config.LMS_EXE), "ls", "--llm", "--json"], stdin=subprocess.DEVNULL, stdout=out,
                           stderr=subprocess.DEVNULL, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
            out.seek(0)
            entries = json.loads(out.read())
    except (OSError, subprocess.SubprocessError, ValueError):
        return set()
    return {entry.get("modelKey") for entry in entries if isinstance(entry, dict)} if isinstance(entries, list) else set()


def _loaded_model() -> tuple[bool, str]:
    """Whether a model is loaded under our name, and which one (its key, "" if LM Studio doesn't say)."""
    out = _lms("ps", "--json").stdout
    try:
        entries = json.loads(out)
    except ValueError:
        return config.MODEL_ID in out, ""
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("identifier") == config.MODEL_ID:
            return True, entry.get("modelKey") or ""
    return False, ""


def prepare(model: str) -> None:
    """Start the LM Studio server and load the model if it is not loaded yet."""
    if not config.LMS_EXE.exists():
        raise RuntimeError(f"not found: {config.LMS_EXE}")
    if not _server_up():
        # Output is not captured: the LM Studio service started by the command would inherit our pipes,
        # and subprocess.run would wait for them to close forever, despite the timeout
        subprocess.run(
            [str(config.LMS_EXE), "server", "start", "--port", str(config.LM_PORT)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=60, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        deadline = time.monotonic() + 30
        while not _server_up():
            if time.monotonic() > deadline:
                raise RuntimeError("server did not start within 30 s")
            time.sleep(1)
    loaded, key = _loaded_model()
    if loaded and key and key != model:  # another model under our name (e.g. the settings changed)
        _lms("unload", config.MODEL_ID)
        loaded = False
    if not loaded:
        # --ttl: if the app closes in the middle of loading, LM Studio unloads the model by itself
        result = _lms(
            "load", model, "--identifier", config.MODEL_ID,
            "--context-length", str(config.CONTEXT_LENGTH), "--gpu", "max", "--ttl", "300", "-y",
            timeout=300,
        )
        if result.returncode != 0:
            raise RuntimeError(f"model failed to load: {clean_output(result.stderr or result.stdout)}")


def ad_text(job: Job) -> str:
    """The ad as the model reads it; the program checks the model's quotes against the same text."""
    return (f"Title: {job.title}\nCompany: {job.company}\nLocation: {job.city}\nSource: {job.source}\n\n"
            f"{job.description[:config.MAX_DESCRIPTION_CHARS]}")


def evaluate(job: Job, rules: str) -> dict:
    """The model's facts about one job with the ad's words for each, read without the CV (grounding.verdict
    decides)."""
    response = requests.post(
        f"{config.LM_URL}/chat/completions",
        json={
            "model": config.MODEL_ID,
            "messages": [
                {"role": "system", "content": rules},
                {"role": "user", "content": ad_text(job)},
            ],
            "temperature": 0,
            "max_tokens": 2000,  # the quotes double the answer
            # No thinking: the model only copies facts out of the ad; Gemma 4 thinks by default, which took 30 s a
            # job and the whole token budget, leaving no answer (LM Studio ignores the flag for other models)
            "reasoning_effort": "none",
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "evaluation", "strict": True, "schema": SCHEMA},
            },
        },
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()
    # Without our model LM Studio silently answers with any loaded one: such an answer is useless
    if data.get("model") != config.MODEL_ID:
        raise ModelLost(f"model {config.MODEL_ID} was unloaded (got an answer from {data.get('model')}), "
                        "evaluation stopped")
    return json.loads(data["choices"][0]["message"]["content"])


def release(wait: bool = True) -> None:
    """Unload the model from VRAM. wait=False: do not wait for it to finish (when the window closes)."""
    try:
        if wait:
            _lms("unload", config.MODEL_ID)
        else:
            subprocess.Popen(
                [str(config.LMS_EXE), "unload", config.MODEL_ID], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
    except (OSError, subprocess.SubprocessError):
        log.exception("Failed to unload model")

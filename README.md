<div align="center">

<img src="docs/icon.png" width="88" alt="">

# Job Finder

**Finds the jobs that match your skills and level, and shows what each ad asks for.**

[![Download JobFinder-Setup.exe](https://img.shields.io/badge/Download-JobFinder--Setup.exe-2ea043?style=for-the-badge)](https://github.com/BuisnessCat/cv_job_finder/releases/latest)

![Latest release](https://img.shields.io/github/v/release/BuisnessCat/cv_job_finder?color=2ea043)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4)
![The AI runs on your PC](https://img.shields.io/badge/AI-runs%20on%20your%20PC-8957e5)
![MIT license](https://img.shields.io/badge/license-MIT-blue)

</div>

![The main window](docs/screenshots/found.png)

Job Finder downloads new listings from seven job sites and lists the ones that mention your skills: jobs of
your level first, and the more of your skills an ad names, the higher. An AI model running on your own graphics
card then reads each listed ad and marks what may stop you, like Czech C1, 3+ years of experience or an office
in another city, with the ad's own words. Nothing is hidden behind a score: you decide where to apply. I made it
while looking for my first Python job in Prague: checking job boards every day got old fast.

## What it does

- **Seven job sites.** junior.guru, Úřad práce, Himalayas, Jobicy, Working Nomads, Remote OK and We Work
  Remotely: your region of Czechia and remote jobs open to it.
- **Your level first.** Jobs whose title names your level (Junior, Intern and the like: trainee, stáž,
  absolvent, graduate…) come first, then the ones that name no level. Senior and medior jobs wait behind
  **Other levels**.
- **Your skills counted.** The **Tags** column shows how many of your skills the ad mentions, also in Czech
  ("v Pythonu", "testování"): the more, the higher in its group.
- **What the ad asks, at a glance.** Under the title, in amber: a language above yours, years of experience,
  a degree, a citizenship, an office out of reach, unpaid work or another main programming language. The card
  shows each with the ad's own words. A mark never hides a job.
- **Old jobs spotted.** Sites bump old listings so they look new; the app remembers when it first saw a job
  and marks reposts.
- **Your applications.** Notes, accepted or rejected, and how long you've been waiting for an answer.
- **What to learn next.** The Insights tab counts the skills jobs want that you don't have yet.
- **Works in the background.** Sits in the tray, looks for new jobs every 3 hours and tells you about new jobs
  of your level.
- **Stays on your computer.** Only the requests to the job sites go out. Your CV and the jobs stay on your
  machine.

## What's new

**1.7.0**
- **No more scores that hide jobs.** The list shows every job that mentions your skills, your level first. The
  old 1–10 score hid most internships: a check found only 13 of 59 junior and intern jobs in the list.
- **Tags** instead of a score: how many of your skills the ad mentions.
- **Marks** under the title: what the ad asks that may stop you, with its own words in the card.
- **The list is there at once**, right after the download. The AI reads the listed ads afterwards, from the top,
  and adds the marks. Without LM Studio the list still works.
- **Other levels** above the list shows the senior and medior jobs. Himalayas' own level of each job counts too.

**1.6.0**
- A stronger AI model, **Gemma 4 12B** (Ministral 3 8B before): it reads the ads more precisely and invents
  fewer skills. The app offers to download it; the old model can be deleted in LM Studio → My Models.
- A job that requires Czech or EU citizenship gets an amber **warning** in the card.
- **Hide removed** above the list hides the jobs their site no longer lists.
- A film in a full-screen browser or player no longer pauses the AI; games still do.

<details>
<summary>Earlier versions</summary>

<br>

- **1.4.1** — the AI reads only the ad, never your CV, and the app checks each skill against your CV itself; the
  job description keeps the site's paragraphs, headings and lists.
- **1.4.0** — verdicts instead of "7 out of 10", a profile in Settings, a big scoring waits for your click.
- **1.3.1** — your CV is copied into the app, so a moved, deleted or busy file doesn't empty the list.
- **1.3.0** — updates install themselves: click **Restart to update**.
- **1.2.0** — the setup gets the AI model for you; junior.guru jobs show where they really come from; C++ and
  C# are never mixed up.
- **1.1.0** — the app tells you when a new version is out.
- **1.0** — the first release: seven job sites, scores, applications, Insights, the tray.

</details>

## Installing

About 20 minutes, most of it waiting for downloads. You don't need Python.

> [!IMPORTANT]
> **You need** Windows 10 or 11, a graphics card that LM Studio supports, about 10 GB of free disk
> space and your CV as a PDF, Markdown or text file (a PDF with real text, not a scan).
> With 10 GB of video memory or more you get the full model (Gemma 4 12B); with less, the app picks a
> smaller one (Gemma 4 E4B), which reads the ads a bit less precisely.

### Step 1 · LM Studio

Download [LM Studio](https://lmstudio.ai), install it and **open it once**: on the first start it
sets up the command-line tool Job Finder uses. Then you can close it. You don't need to download a
model there.

### Step 2 · Job Finder

Download **JobFinder-Setup.exe** from the
[latest release](https://github.com/BuisnessCat/cv_job_finder/releases/latest) and run it. It
installs into your user folder and adds shortcuts to the desktop and the Start menu.

> [!TIP]
> If Windows says **"Windows protected your PC"**, click **More info**, then **Run anyway**. The app
> isn't signed: a code signature costs money every year.

### Step 3 · First start

1. **AI model.** If LM Studio or the AI model is missing, the setup starts with them. The model downloads
   with one click: about 7.5 GB, or 6 GB for the smaller one. You can go on while it downloads.
2. **Setup.** Pick your CV, check the skills the app found in it and choose your main skill, like
   Python or Java. Then the kinds of work you want (Backend, Data, QA…), your city, whether remote is fine and
   your level (you can pick several, like Intern and Junior). Last, your education, work experience and the
   languages you speak.
3. **Start search.** The list fills as soon as the jobs are downloaded, in a minute or two. Then the AI reads
   the listed ads, about 25 seconds each on an RTX 3060, and adds the marks as it goes. Later only new ads are
   read.

## Day to day

- **Closing the window doesn't quit the app.** It stays in the tray next to the clock. To quit,
  right-click the icon and choose **Quit**.
- **New jobs come in by themselves**, at start and every 3 hours, and go straight into the list; the AI reads
  the new ones after. A big reading (after an update, more than 40 ads) doesn't start on its own: the
  **Refresh** button turns into **Read the ads (about N min)**, so you choose when the graphics card is busy.
- **Your CV** is copied into the app when you choose it, so the app keeps working if the file is moved,
  deleted or open in another program. When you edit the file itself (the same PDF or document), the app notices
  it and the cards follow the new version in a moment, without reading the ads again.
- **Settings**, at the top of the window, changes anything from the setup, also while the AI is reading.
  Nothing is read again: a new profile, skills or CV update the list in a few seconds, and a new city, level or
  skills also start a new search.
- **How the list is built:** the app sorts every job by itself, without the AI. The level comes from the
  title, or from the site when the title names none (Himalayas gives each job one). For a beginner, a job from
  a general board (any but junior.guru) that names no level counts as another level: such ads are written for
  experienced people. The tags are your skills from Settings that the ad mentions. The AI reads only the ad,
  never your CV, and copies the ad's words for every fact; the app checks each quote is really in the ad and
  turns the strong facts into marks. The card also checks each skill the ad requires against your CV: ✓ you
  have it, ≈ a similar one (Flask for FastAPI), ✕ not.
- **The description** in the card keeps the site's paragraphs, headings and lists, and colours the technologies:
  green if your CV has them, red if not.

  ![A job's description with the technologies coloured](docs/screenshots/description.png)

- **Games and the model share the video memory**, so the app pauses the AI's reading while a full-screen game
  is running and picks it up later. A film in a full-screen browser or player doesn't pause it.
- **Updating:** the app downloads a new version by itself and shows a green **Restart to update** button
  (and a notification, if it's in the tray). Click it: Job Finder closes, updates and opens again in a few
  seconds. If you don't, the update is installed when you quit the app. Your jobs, applications and settings
  stay: they live in `%LOCALAPPDATA%\Job Finder`, apart from the app. Versions before 1.3.0 can't do this yet:
  update them once by hand, with the new `JobFinder-Setup.exe` from the latest release.
- **Uninstalling:** Start menu → **Uninstall Job Finder** (it isn't listed in Windows Settings → Apps).
  Your data stays in
  `%LOCALAPPDATA%\Job Finder`: delete that folder too if you don't need it. The model can be deleted
  in LM Studio under **My Models**.

<details>
<summary><b>If something goes wrong</b></summary>

<br>

| What you see | What to do |
|---|---|
| "Windows protected your PC" | Click **More info** → **Run anyway**. |
| "Job Finder is running. Close it…" during setup | Right-click the icon next to the clock → **Quit**, then run the setup again. |
| The **AI model** step or **Getting ready** says LM Studio isn't installed, but it is | Open LM Studio once and click **Check again**. |
| The model download failed | Check the internet connection and click **Download model** again, or download "Gemma 4" in LM Studio. |
| A green **Get AI model** button at the top | LM Studio or the AI model is missing. Click it and follow the window. The list works meanwhile; the AI reads the ads when the download has finished. |
| `LM Studio: model failed to load` | Wait until the model has downloaded, or close games and other heavy apps to free video memory. Then click **Refresh**. |
| Windows Security or Smart App Control blocks the setup | Allow it in Windows Security, or run the app from the source code (below). |
| The AI reads very slowly or times out | Something else is using the graphics card. Close it and click **Refresh**. |
| `Himalayas: error (521 …)` or another site error | That site is down for a while. The others still work; click **Refresh** later. |
| Anything else | Every error is written to `job_finder.log` in `%LOCALAPPDATA%\Job Finder`. |

</details>

<details>
<summary><b>For developers: running from the source code</b></summary>

<br>

For developers, or if you'd rather not run an unsigned exe. You need Python 3.11 and LM Studio.

```powershell
git clone https://github.com/BuisnessCat/cv_job_finder.git JobFinder
cd JobFinder
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` makes a virtual environment and a Job Finder shortcut on the desktop. Run this way, the
app keeps its data in the project folder. Don't also run the setup on the same computer: it would take
over the shortcut.

- **Build the setup:** `powershell -ExecutionPolicy Bypass -File build.ps1` → `dist\JobFinder-Setup.exe`
- **Run the tests:** `.venv\Scripts\python -m pytest tests -q` (a few seconds, no internet or LM Studio needed)
- **Models and job site queries:** `job_finder/config.py`
- **What the AI is asked:** `RULES` in `job_finder/llm.py` (changing it makes the AI read every ad again on the
  next refresh). **How the list and the marks are made:** `job_finder/levels.py` and `job_finder/grounding.py`
  (apply at once, without the AI).

</details>

## About

I use Job Finder for my own job search and keep improving it based on what I see there: which jobs it
misses, which ones it puts too high or too low.

I built it with [Claude Code](https://claude.com/claude-code), Anthropic's AI coding assistant. My part
was the product: what the app should do, how it should look and work, which trade-offs to make, and
testing every change on my real job search. Claude did most of the coding. The design notes and plans
are in [`docs/superpowers/`](docs/superpowers/), and [`docs/how-it-works.ru.md`](docs/how-it-works.ru.md)
explains how the parts fit together (both in Russian).

Licensed under MIT.

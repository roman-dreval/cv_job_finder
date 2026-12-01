<div align="center">

<img src="docs/icon.png" width="88" alt="">

# Job Finder

**Finds the internships and junior jobs for your main skill on seven job sites, every few hours.**

[![Download JobFinder-Setup.exe](https://img.shields.io/badge/Download-JobFinder--Setup.exe-2ea043?style=for-the-badge)](https://github.com/roman-dreval/cv_job_finder/releases/latest)

![Latest release](https://img.shields.io/github/v/release/roman-dreval/cv_job_finder?color=2ea043)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4)
![MIT license](https://img.shields.io/badge/license-MIT-blue)

</div>

![The main window](docs/screenshots/found.png)

Job Finder downloads new listings from seven job sites and shows only the ones for you: the ad names your main
skill, like Python, and your level, like Intern or Junior. It knows the other names of a level too: trainee, stáž,
absolvent, graduate, entry-level, Engineer I and many more. The list is short enough to read yourself, so you decide
where to apply. I made it while looking for my first Python job in Prague: checking job boards every day got old
fast.

## What it does

- **Seven job sites.** junior.guru, Úřad práce, Himalayas, Jobicy, Working Nomads, Remote OK and We Work
  Remotely: your region of Czechia and remote jobs open to it.
- **Only your jobs.** The ad names your main skill (also in Czech forms, like "v Pythonu") and your level. The
  level comes from the title, from the site (Himalayas gives each job one) or from the ad's own words ("vhodné i pro
  absolventy", "no prior experience required"). A job that names no level isn't shown.
- **The many names of a level**, in English, Czech, Slovak, German and Polish. Intern: internship, trainee, stáž,
  praktikant, brigáda, absolvent, graduate, working student, Werkstudent. Junior: entry-level, new grad, early
  career, začínající, Associate Engineer, Engineer I, L1. The same for mid, senior and lead, so a "Senior" or
  "Engineer III" job never slips in.
- **A calm list.** Each job is a card: the title and how fresh it is, then the company, the place and its level,
  **Intern** or **Junior**. The newest come first; the card on the right shows which of your skills the ad names.
- **In seconds, on any computer.** No AI model and no graphics card: the list is ready right after the download.
- **Old jobs spotted.** Sites bump old listings so they look new; the app remembers when it first saw a job
  and marks reposts.
- **Your applications.** Notes, accepted or rejected, and how long you've been waiting for an answer.
- **What to learn next.** The Insights tab counts the technologies the jobs of your list name, and which of them
  your skills lack.
- **Works in the background.** Sits in the tray, looks for new jobs every 3 hours and tells you about new jobs for
  you.
- **Stays on your computer.** Only the requests to the job sites go out. Your CV and the jobs stay on your
  machine.

## What's new

**2.0.0**
- **No AI.** The list is every job that names your main skill and your level, and you read it yourself. Reading
  the ads with a local model took an hour and still judged them oddly. LM Studio and the model aren't needed any
  more: you can delete the model in LM Studio → My Models, or LM Studio itself.
- **Many more names of each level**, and an ad's own words welcoming beginners count as your level.
- **A calmer list**: each job is a card with its level mark, Intern or Junior, and no numbers; the newest come first.
- **The card** shows the level and who names it, your skills the ad names, and the ad itself right away, with only
  your CV's technologies in green.
- **Settings** ask only what the list needs: your CV and skills, the city, remote and your levels.

<details>
<summary>Earlier versions</summary>

<br>

- **1.6.0** — the Gemma 4 12B model, a warning for jobs that require a citizenship, **Hide removed**.
- **1.4.1** — the job description keeps the site's paragraphs, headings and lists.
- **1.4.0** — verdicts instead of "7 out of 10".
- **1.3.1** — your CV is copied into the app, so a moved, deleted or busy file doesn't empty the list.
- **1.3.0** — updates install themselves: click **Restart to update**.
- **1.2.0** — junior.guru jobs show where they really come from; C++ and C# are never mixed up.
- **1.1.0** — the app tells you when a new version is out.
- **1.0** — the first release: seven job sites, scores, applications, Insights, the tray.

</details>

## Installing

About 5 minutes. You don't need Python.

> [!IMPORTANT]
> **You need** Windows 10 or 11 and your CV as a PDF, Markdown or text file (a PDF with real text, not a scan).

### Step 1 · Job Finder

Download **JobFinder-Setup.exe** from the
[latest release](https://github.com/roman-dreval/cv_job_finder/releases/latest) and run it. It
installs into your user folder and adds shortcuts to the desktop and the Start menu.

> [!TIP]
> If Windows says **"Windows protected your PC"**, click **More info**, then **Run anyway**. The app
> isn't signed: a code signature costs money every year.

### Step 2 · First start

1. **Setup.** Pick your CV, check the skills the app found in it and choose your main skill, like Python or Java.
   Then your city, whether remote is fine and your level (you can pick several, like Intern and Junior).
2. **Start search.** The list is ready in a minute or two, as soon as the jobs are downloaded.

## Day to day

- **Closing the window doesn't quit the app.** It stays in the tray next to the clock. To quit,
  right-click the icon and choose **Quit**.
- **New jobs come in by themselves**, at start and every 3 hours; **Refresh** looks right away.
- **Settings**, at the top of the window, changes anything from the setup. New skills or levels update the list
  in a few seconds; a new city, level or main skill also starts a new search.
- **The card** shows the job's level and who names it (the title, the site or the ad's words), your skills the ad
  names, and the description: it keeps the site's paragraphs, headings and lists, and colours your CV's
  technologies green.

  ![A job's description with your CV's technologies in green](docs/screenshots/description.png)

- **Your CV** is copied into the app when you choose it, so the app keeps working if the file is moved,
  deleted or open in another program. When you edit the file itself, the app notices it on the next refresh.
- **Updating:** the app downloads a new version by itself and shows a green **Restart to update** button
  (and a notification, if it's in the tray). Click it: Job Finder closes, updates and opens again in a few
  seconds. If you don't, the update is installed when you quit the app. Your jobs, applications and settings
  stay: they live in `%LOCALAPPDATA%\Job Finder`, apart from the app. Versions before 2.0.0 can't do this (the
  project moved on GitHub): update them once by hand, with the new `JobFinder-Setup.exe` from the latest release.
- **Uninstalling:** Start menu → **Uninstall Job Finder** (it isn't listed in Windows Settings → Apps).
  Your data stays in `%LOCALAPPDATA%\Job Finder`: delete that folder too if you don't need it.

<details>
<summary><b>If something goes wrong</b></summary>

<br>

| What you see | What to do |
|---|---|
| "Windows protected your PC" | Click **More info** → **Run anyway**. |
| "Job Finder is running. Close it…" during setup | Right-click the icon next to the clock → **Quit**, then run the setup again. |
| Windows Security or Smart App Control blocks the setup | Allow it in Windows Security, or run the app from the source code (below). |
| `Himalayas: error (521 …)` or another site error | That site is down for a while. The others still work; click **Refresh** later. |
| The list is empty | Check your main skill and levels in **Settings**: only the jobs that name both are shown. |
| Anything else | Every error is written to `job_finder.log` in `%LOCALAPPDATA%\Job Finder`. |

</details>

<details>
<summary><b>For developers: running from the source code</b></summary>

<br>

For developers, or if you'd rather not run an unsigned exe. You need Python 3.11.

```powershell
git clone https://github.com/roman-dreval/cv_job_finder.git JobFinder
cd JobFinder
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` makes a virtual environment and a Job Finder shortcut on the desktop. Run this way, the
app keeps its data in the project folder. Don't also run the setup on the same computer: it would take
over the shortcut.

- **Build the setup:** `powershell -ExecutionPolicy Bypass -File build.ps1` → `dist\JobFinder-Setup.exe`
- **Run the tests:** `.venv\Scripts\python -m pytest tests -q` (a few seconds, no internet needed)
- **Job site queries:** `job_finder/config.py`
- **How the list is made:** the names of the levels in `job_finder/levels.py`, the skills and the card in
  `job_finder/grounding.py`, the dictionary of technologies in `job_finder/insights.py`.

</details>

## About

I use Job Finder for my own job search and keep improving it based on what I see there: which jobs it
misses, which ones it shows by mistake.

I built it with [Claude Code](https://claude.com/claude-code), Anthropic's AI coding assistant. My part
was the product: what the app should do, how it should look and work, which trade-offs to make, and
testing every change on my real job search. Claude did most of the coding. The design notes and plans
are in [`docs/superpowers/`](docs/superpowers/), and [`docs/how-it-works.ru.md`](docs/how-it-works.ru.md)
explains how the parts fit together (both in Russian).

Licensed under MIT.

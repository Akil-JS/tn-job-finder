# TN Career Assistant — Tamil Nadu Job & Company Finder

FastAPI webapp in `d:\Sindhu\tn-job-finder` (deployed at `https://tn-job-finder.onrender.com/`) to discover **exact open job requisitions**, verified Tamil Nadu employers, AI career coaching, tailored `.docx` cover letters, and interview prep matched to a candidate resume.

## What's Inside (Phase 1, Phase 2 & Webapp UI)

### 1. Exact Open Job Postings & Live ATS Feeds (`app/jobs_fetcher.py`)
- **Live Direct Postings (`/api/jobs`, `/api/companies/{id}/jobs`)**: Queries public ATS endpoints (Workday CXS, Oracle Cloud HCM, SmartRecruiters, Vee Healthtek live board) plus DuckDuckGo exact job-requisition fallback so **Apply Exact Job** and **Exact Jobs** open real postings instead of generic company homepages.
- **Deep-Filtered Portal Links & HR Lookup**: Every employer includes city/role-filtered direct links for Careers search, Naukri, LinkedIn TN jobs, Walk-In Drives, and HR / Recruiter lookup.
- **Daily Job Snapshot Refresh**: Runs automatically every day at 08:00 AM IST via [.github/workflows/daily-jobs.yml](.github/workflows/daily-jobs.yml) and commits updates to `app/open_jobs_snapshot.json`.

### 2. Job Fit Analyzer, Follow-Up Alerts & Interview Prep (`app/assistant.py`)
- **Job Fit & Gap Analyzer (`/api/assistant/analyze`)**: Paste any job description (or click **Analyze Fit** on any open job) to score skill overlap, identify preferred gaps (e.g., CPC / MedDRA / Pharmacovigilance), generate tailored resume bullets, and download a formatted **`.docx` Cover Letter** (`/api/export/cover-docx`).
- **Follow-Up Reminders & Prep Bank (`/api/assistant/prep`)**: Flags applications sitting in `Applied` for 5+ days and provides interactive Q&A accordions for ICD-10/CPT/HCPCS, Pharmacovigilance, and Hospital MRD interviews.

### 3. AI Career Copilot (`/api/assistant/chat`)
- Interactive assistant modal with quick-start TN prompts and an optional **Gemini AI Key** field (or `GEMINI_API_KEY` environment variable on Render) using the Gemini Interactions REST API, with automatic smart offline guidance when no key is set.

### 4. Modern Webapp Shell & Theme Studio
- Responsive **Desktop Sidebar + Mobile `<dialog>` Navigation Drawer**, **Light / Dark / System** appearance toggle, **6 Accent Presets + Custom Color Picker** with automatic text contrast adaptation, **Layout Density** (`Comfortable` / `Compact`), and **Corner Style** (`Rounded` / `Sharp Pro` / `Soft Pill`).
- **Cloud-Synced Application Tracker**: Auto-saves to browser `localStorage`, syncs via `/api/tracker/sync`, exports 4-sheet `.xlsx` (including Open Job Postings), `.csv`, and portable `.json` backups.

---

## Local Windows Run

Double-click `run.bat`, or run in PowerShell:

```powershell
cd d:\Sindhu\tn-job-finder
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). To manually refresh the daily job snapshot locally:

```powershell
python scripts/refresh_open_jobs.py
```

---

## Environment & API Key Configuration

- **Local Development (`d:\Sindhu\tn-job-finder\.env`):** Put `GEMINI_API_KEY=<your-key>` inside `.env` (already listed in `.gitignore`, loaded automatically by `app/main.py` at startup). Never commit `.env` or API keys to Git.
- **Render Hosting (`GEMINI_API_KEY`):** Declared in `render.yaml` (`sync: false`). Add `GEMINI_API_KEY` inside Render Dashboard -> **Environment** -> **Environment Variables**. If omitted, the app automatically uses its built-in offline B.Pharm & Medical Coding career assistant, and users can also enter a session key cleanly inside the **B.Pharm AI Copilot** panel.
- Personal candidate resumes (`.pdf`, `.docx`, `data/`) are excluded from Git via `.gitignore` so no personal phone/email/address is committed.

---

## Automated CI/CD (GitHub Actions + Render)

Every push to `main` automatically runs through:
1. **GitHub Actions CI** ([.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml)): Checks `static/app.js` syntax, compiles Python modules, and runs `pytest -v`.
2. **Render Auto-Deploy (`autoDeployTrigger: checksPass`):** Configured in [render.yaml](render.yaml) so Render deploys automatically when CI passes.

---

## Run Tests

```powershell
cd d:\Sindhu\tn-job-finder
python -m pytest -v
```

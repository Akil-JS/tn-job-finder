# Tamil Nadu Job & Company Finder

FastAPI web dashboard in `d:\Sindhu\tn-job-finder` to discover Tamil Nadu employers and healthcare/medical coding openings matched to a resume, with a built-in Application Tracker, Cover Letter Helper, and Excel/CSV exports.

## Features
- **Resume Parser & Match Scoring**: Automatically reads `D:\NEW Downloads\Nanjundeshwari_G_Resume.pdf` locally, or lets you upload any `.pdf`, `.docx`, or `.txt` resume in the **Resume Profile** dialog (cached privately in your browser's `localStorage` and synced across cloud restarts).
- **Verified Tamil Nadu Directory**: 55 curated employers across Medical Coding & RCM, Pharma / Clinical Research / Pharmacovigilance, Hospitals & Diagnostics, and Healthcare BPM across major Tamil Nadu hubs, all 38 districts, and nearby-hub expansion (e.g., `Mettur` -> `Salem`, `Erode`, `Namakkal`, `Coimbatore`).
- **Live Web & Map Discovery**: Zero-API-key discovery via DuckDuckGo (with Wikidata & Wikipedia open fallbacks) and OpenStreetMap Nominatim for any Tamil Nadu city or town, plus one-click launchers for Naukri, Indeed India, LinkedIn, Foundit, and Tamil Nadu Private Jobs Portal.
- **Persistent Application Tracker**: Track companies across `To Apply`, `Applied`, `Follow-up`, `Interview`, `Offer`, and `Archived`. Saved automatically in **browser `localStorage` + server sync**, with 1-click **Backup (.json)** / **Restore (.json)** and `.csv` / `.xlsx` exports.

---

## Local Windows Run

Double-click `run.bat`, or run in PowerShell:

```powershell
cd d:\Sindhu\tn-job-finder
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

---

## Free Cloud Hosting via GitHub + Render (No Credit Card)

This repository includes `render.yaml`, `Dockerfile`, `.gitignore` (excludes `data/` and personal resumes), and `/health`.

1. **Create a Private GitHub repository** (recommended) and push `d:\Sindhu\tn-job-finder`:
   ```powershell
   cd d:\Sindhu\tn-job-finder
   git init
   git add .
   git commit -m "Initial TN Job Finder app"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```
2. **Deploy on Render (Free Plan):**
   - Sign in to [Render](https://render.com) with your GitHub account.
   - Click **New +** -> **Blueprint** (auto-reads `render.yaml`) **or Web Service** -> select your GitHub repo.
   - If using **Web Service**, verify:
     - **Runtime:** `Python 3`
     - **Build Command:** `pip install -r requirements.txt`
     - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
     - **Health Check Path:** `/health`
     - **Instance Type:** `Free`
3. **Upload Resume Once & Use Tracker:**
   - Open your Render URL, click **Resume Profile**, and upload `Nanjundeshwari_G_Resume.pdf`.
   - Your parsed resume, custom companies, and **Application Tracker** are stored in your browser (`localStorage`) and automatically re-sync with the Render backend whenever Render wakes from sleep.
   - Use **Backup (.json)** in the Application Tracker anytime to save or move your tracker between devices.

---

## Automated CI/CD (GitHub Actions + Render)

Every push to `main` automatically runs through:
1. **GitHub Actions CI** ([.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml)): Checks `static/app.js` syntax, compiles Python modules, and runs `pytest -v`.
2. **Render Auto-Deploy (`autoDeployTrigger: checksPass`):** Configured in [render.yaml](render.yaml) so Render automatically deploys `https://tn-job-finder.onrender.com/` as soon as the GitHub Actions check passes (and skips deploying if tests fail).

To deploy any future update:
```powershell
git add .
git commit -m "Describe your update"
git push origin main
```

---

## Run Tests

```powershell
cd d:\Sindhu\tn-job-finder
python -m pytest -v
```

"""Unit and API tests for Tamil Nadu Job & Company Finder."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.discovery import _parse_ddg_lite
from app.main import create_app
import app.resume_parser as resume_parser
from app.resume_parser import DEFAULT_RESUME_PATH, get_default_profile, load_resume_from_file, parse_resume_text


def test_default_resume_parses_nanjundeshwari():
    if DEFAULT_RESUME_PATH.exists():
        profile = load_resume_from_file(DEFAULT_RESUME_PATH)
        assert "Nanjundeshwari" in profile.name
        assert "@" in profile.email and "." in profile.email
        assert profile.phone
        assert "ICD-10" in profile.skills
        assert "CPT" in profile.skills
        assert "HCPCS" in profile.skills
        assert "Pharmacy (B.Pharm)" in profile.skills
        assert profile.preferred_city in ("Mettur", "Salem")


def test_parse_custom_resume_text():
    profile = parse_resume_text(
        "PRIYA R\nPharmacovigilance Associate\nEmail: priya@example.com\nPhone: +91-9876543210\n"
        "Address: Chennai, Tamil Nadu 600001\nB.Pharm graduate experienced in MedDRA and ICSR.",
        source_file="sample.txt",
    )
    assert profile.name == "Priya R"
    assert profile.preferred_city == "Chennai"
    assert "Pharmacovigilance" in profile.skills
    assert "Pharmacy (B.Pharm)" in profile.skills


def test_ddg_lite_parser():
    sample_html = """
    <html><body>
      <table>
        <tr><td><a class="result-link" href="https://www.omegahms.com/careers/">Omega Healthcare Careers</a></td></tr>
        <tr><td class="result-snippet">Hiring Medical Coding Trainees in Chennai and Trichy.</td></tr>
      </table>
    </body></html>
    """
    items = _parse_ddg_lite(sample_html)
    assert len(items) == 1
    assert items[0]["url"] == "https://www.omegahms.com/careers/"
    assert "Omega Healthcare" in items[0]["title"]
    assert "Trichy" in items[0]["snippet"]


def test_api_companies_and_mettur_nearby(tmp_path: Path):
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    assert "Tamil Nadu Company" in home.text

    # Mettur with nearby hubs should surface Salem / Coimbatore companies like Vee Healthtek & Sagility
    res = client.get("/api/companies", params={"city": "Mettur", "include_nearby": "true", "domain": "medical-coding"})
    assert res.status_code == 200
    data = res.json()
    names = [c["name"] for c in data["companies"]]
    assert any("Vee Healthtek" in n for n in names)
    assert data["companies"][0]["match_score"] >= 70


def test_custom_company_tracker_cover_and_exports(tmp_path: Path):
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    # 1. Add custom company
    add_res = client.post(
        "/api/companies/custom",
        json={
            "name": "Salem Clinical Coding Center",
            "domain": "medical-coding",
            "cities": ["Salem"],
            "careers_url": "https://example.com/careers",
            "target_roles": ["Medical Coding Trainee"],
            "skills_keywords": ["ICD-10", "CPT"],
        },
    )
    assert add_res.status_code == 200
    comp_id = add_res.json()["id"]

    # Verify it appears in filtered directory
    list_res = client.get("/api/companies", params={"city": "Salem", "q": "Salem Clinical"})
    assert list_res.status_code == 200
    assert list_res.json()["count"] == 1

    # 2. Tracker CRUD
    app_res = client.post(
        "/api/applications",
        json={
            "company_id": comp_id,
            "company_name": "Salem Clinical Coding Center",
            "city": "Salem",
            "role": "Medical Coding Trainee",
            "apply_url": "https://example.com/careers",
            "status": "Applied",
        },
    )
    assert app_res.status_code == 200
    app_id = app_res.json()["id"]
    assert app_res.json()["applied_date"]

    patch_res = client.patch(f"/api/applications/{app_id}", json={"status": "Interview", "notes": "HR call scheduled"})
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "Interview"

    # 3. Cover letter helper
    cover_res = client.post(
        "/api/cover-letter",
        json={
            "company_name": "Vee Healthtek",
            "city": "Salem",
            "role": "Medical Coding Trainee",
            "domain": "medical-coding",
        },
    )
    assert cover_res.status_code == 200
    cover = cover_res.json()
    assert "Vee Healthtek" in cover["email_body"]
    assert "ICD-10" in cover["email_body"]

    # 4. Excel & CSV exports
    xlsx_res = client.get("/api/export/xlsx", params={"city": "Salem"})
    assert xlsx_res.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert "TN Matched Companies" in wb.sheetnames
    assert "Application Tracker" in wb.sheetnames
    assert "Candidate Profile" in wb.sheetnames

    csv_res = client.get("/api/export/csv", params={"kind": "applications"})
    assert csv_res.status_code == 200
    assert "Salem Clinical Coding Center" in csv_res.text

    # 5. Resume upload
    upload_res = client.post(
        "/api/resume/upload",
        files={"file": ("test_resume.txt", b"ANITHA S\nMedical Coder\nChennai\nICD-10 CPT B.Pharm", "text/plain")},
    )
    assert upload_res.status_code == 200
    assert upload_res.json()["name"] == "Anitha S"

    reset_res = client.post("/api/profile/reset")
    assert reset_res.status_code == 200
    expected_name = "Nanjundeshwari" if DEFAULT_RESUME_PATH.exists() else "Candidate Profile"
    assert expected_name in reset_res.json()["name"]

    del_app = client.delete(f"/api/applications/{app_id}")
    assert del_app.status_code == 200
    del_comp = client.delete(f"/api/companies/custom/{comp_id}")
    assert del_comp.status_code == 200


def test_health_tracker_sync_and_pii_free_cloud_fallback(tmp_path: Path, monkeypatch):
    # Verify PII-free cloud starter fallback when local Windows PDF doesn't exist
    monkeypatch.setattr(resume_parser, "DEFAULT_RESUME_PATH", tmp_path / "missing_resume.pdf")
    fallback = get_default_profile(tmp_path / "empty_cache.json")
    assert fallback.email == ""
    assert fallback.phone == ""
    assert "ICD-10" in fallback.skills

    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Simulate Render container wake-up restoring browser localStorage state
    sync_res = client.post(
        "/api/tracker/sync",
        json={
            "applications": [
                {
                    "id": "app-cloud01",
                    "company_name": "Omega Healthcare",
                    "city": "Chennai",
                    "role": "Medical Coding Trainee",
                    "status": "Applied",
                    "applied_date": "2026-12-01",
                    "notes": "Applied via careers portal",
                    "updated_at": "2026-12-01T18:00:00",
                }
            ],
            "custom_companies": [
                {
                    "id": "custom-salem01",
                    "name": "Salem Coding Lab",
                    "domain": "medical-coding",
                    "cities": ["Salem"],
                    "careers_url": "https://example.com/jobs",
                }
            ],
            "profile": {
                "name": "Cloud Candidate",
                "headline": "Medical Coding Trainee",
                "email": "cloud@example.com",
                "phone": "+91-9000000000",
                "address": "Salem, Tamil Nadu",
                "preferred_city": "Salem",
                "skills": ["ICD-10", "CPT"],
            },
        },
    )
    assert sync_res.status_code == 200
    body = sync_res.json()
    assert len(body["applications"]) == 1
    assert body["applications"][0]["company_name"] == "Omega Healthcare"
    assert len(body["custom_companies"]) == 1
    assert body["profile"]["name"] == "Cloud Candidate"

    # Verify synced tracker item appears in /api/applications and XLSX export
    apps_res = client.get("/api/applications")
    assert apps_res.status_code == 200
    assert apps_res.json()["count"] == 1

    xlsx_res = client.get("/api/export/xlsx")
    assert xlsx_res.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    ws_tracker = wb["Application Tracker"]
    assert ws_tracker.cell(row=2, column=1).value == "Omega Healthcare"
    assert "Open Job Postings" in wb.sheetnames


def test_open_jobs_and_company_exact_jobs(tmp_path: Path, monkeypatch):
    import app.jobs_fetcher as jobs_fetcher
    import app.main as main_mod

    sample_jobs = [
        {
            "id": "job-test-salem",
            "company_id": "vee-healthtek",
            "company_name": "Vee Healthtek",
            "domain": "medical-coding",
            "title": "Medical Coding Trainee Walk-In (B.Pharm Fresher)",
            "city": "Salem",
            "location": "Salem, Tamil Nadu",
            "posted_date": "Today",
            "apply_url": "https://www.veehealthtek.com/careers/salem-trainee",
            "source_ats": "Vee Healthtek Career Board",
            "summary": "Fresher walk-in drive for B.Pharm graduates trained in ICD-10, CPT, and HCPCS.",
        },
        {
            "id": "job-test-chennai",
            "company_id": "omega-healthcare",
            "company_name": "Omega Healthcare",
            "domain": "medical-coding",
            "title": "Junior Medical Coder - CPC Certified",
            "city": "Chennai",
            "location": "Chennai, Tamil Nadu",
            "posted_date": "2 days ago",
            "apply_url": "https://omega.example.com/job/123",
            "source_ats": "Oracle Cloud HCM",
            "summary": "Seeking certified CPC coders for inpatient coding.",
        },
    ]

    monkeypatch.setattr(main_mod, "collect_live_open_jobs", lambda city="", query="", include_web=False: sample_jobs)
    monkeypatch.setattr(jobs_fetcher, "_fetch_vee_openings", lambda company, client=None: [sample_jobs[0]])

    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    # Refresh triggers live collector mock & persists to open_jobs_cache.json
    res = client.get("/api/jobs", params={"city": "Salem", "fresher_only": "true", "walkin_only": "true", "refresh": "true"})
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 1
    assert data["jobs"][0]["company_name"] == "Vee Healthtek"
    assert data["jobs"][0]["fresher_fit"] == "Fresher Eligible"
    assert data["jobs"][0]["is_walkin"] is True

    # Per-company exact jobs modal endpoint
    comp_res = client.get("/api/companies/vee-healthtek/jobs", params={"city": "Salem"})
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert "Vee Healthtek" in comp_data["company_name"]
    assert comp_data["count"] == 1
    assert comp_data["jobs"][0]["apply_url"] == "https://www.veehealthtek.com/careers/salem-trainee"
    assert len(comp_data["deep_links"]) >= 3

    missing_res = client.get("/api/companies/does-not-exist/jobs")
    assert missing_res.status_code == 404


def test_assistant_fit_prep_copilot_and_cover_docx(tmp_path: Path, monkeypatch):
    from docx import Document

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    # 1. Job Fit Analyzer
    fit_res = client.post(
        "/api/assistant/analyze",
        json={
            "title": "Medical Coding Trainee",
            "company_name": "Vee Healthtek",
            "city": "Salem",
            "jd_text": "Hiring B.Pharm fresher graduates trained in ICD-10, CPT, HCPCS, medical terminology. AAPC CPC preferred.",
        },
    )
    assert fit_res.status_code == 200
    fit = fit_res.json()
    assert fit["fit_score"] >= 70
    assert "ICD-10-CM / ICD-10" in fit["matched_skills"]
    assert any("CPC" in s for s in fit["missing_or_preferred"])
    assert len(fit["tailored_bullets"]) >= 2

    # 2. Create stale Applied entry -> Follow-up Alert + Prep Bank
    client.post(
        "/api/applications",
        json={
            "company_name": "Sagility",
            "city": "Coimbatore",
            "role": "Medical Coding Trainee",
            "status": "Applied",
            "applied_date": "2026-01-01",
        },
    )
    prep_res = client.get("/api/assistant/prep", params={"domain": "medical-coding"})
    assert prep_res.status_code == 200
    prep = prep_res.json()
    assert len(prep["followup_alerts"]) == 1
    assert prep["followup_alerts"][0]["company_name"] == "Sagility"
    assert "medical-coding" in prep["interview_bank"]
    assert "hr-fresher" in prep["interview_bank"]

    # 3. AI Copilot built-in offline assistant
    chat_res = client.post(
        "/api/assistant/chat",
        json={"message": "Check my follow-ups and pending applications", "city": "Salem", "domain": "medical-coding"},
    )
    assert chat_res.status_code == 200
    chat_data = chat_res.json()
    assert chat_data["mode"] == "built-in-assistant"
    assert "Sagility" in chat_data["reply"]

    # 4. Tailored Cover Letter .docx download
    docx_res = client.post(
        "/api/export/cover-docx",
        json={
            "company_name": "Vee Healthtek",
            "city": "Salem",
            "role": "Medical Coding Trainee",
            "domain": "medical-coding",
            "tailored_objective": fit["tailored_objective"],
            "tailored_bullets": fit["tailored_bullets"],
        },
    )
    assert docx_res.status_code == 200
    assert "wordprocessingml" in docx_res.headers["content-type"]
    parsed_doc = Document(io.BytesIO(docx_res.content))
    full_text = "\n".join(p.text for p in parsed_doc.paragraphs)
    assert "Vee Healthtek" in full_text
    assert "Salem" in full_text


def test_bpharm_copilot_tracks_status_and_gemini_interactions(tmp_path: Path, monkeypatch):
    import httpx
    import app.assistant as assistant_mod

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    # 1. Status endpoint without key
    st_res = client.get("/api/assistant/status")
    assert st_res.status_code == 200
    st = st_res.json()
    assert st["gemini_configured"] is False
    assert "pharmacovigilance" in st["tracks"]
    assert "qa-qc-pharma" in st["tracks"]

    # 2. Specialized B.Pharm offline tracks (PV + QA/QC + Hospital)
    pv_res = client.post(
        "/api/assistant/chat",
        json={"message": "Explain ICSR and MedDRA roles in TN", "focus_area": "pharmacovigilance"},
    )
    assert pv_res.status_code == 200
    assert "ICSR" in pv_res.json()["reply"]
    assert "MedDRA" in pv_res.json()["reply"]

    qa_res = client.post(
        "/api/assistant/chat",
        json={"message": "Prepare me for QA QC interview", "focus_area": "qa-qc-pharma"},
    )
    assert qa_res.status_code == 200
    assert "ALCOA+" in qa_res.json()["reply"]
    assert "OOS" in qa_res.json()["reply"]

    # 3. Gemini Interactions API mock with auth-key header
    class _FakeResponse:
        status_code = 200

        def json(self):
            return {
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "B.Pharm roles in Chennai include PV Associate at IQVIA."}],
                    }
                ],
            }

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, headers=None, json=None):
            assert "/v1beta/interactions" in url
            assert headers.get("x-goog-api-key") == "AQ.fake-unit-test-key"
            assert headers.get("Api-Revision") == assistant_mod.API_REVISION
            assert "B.Pharm" in (json.get("system_instruction") or "")
            return _FakeResponse()

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    gem_res = client.post(
        "/api/assistant/chat",
        headers={"X-Gemini-Api-Key": ' "AQ.fake-unit-test-key" '},
        json={
            "message": "Top PV companies in Chennai?",
            "city": "Chennai",
            "focus_area": "pharmacovigilance",
            "history": [{"role": "user", "text": "Hi"}],
        },
    )
    assert gem_res.status_code == 200
    gem_data = gem_res.json()
    assert gem_data["mode"].startswith("gemini:")
    assert "IQVIA" in gem_data["reply"]

    class _FailResponse:
        status_code = 503

        def json(self):
            return {"error": {"code": "service_unavailable"}}

    class _FailClient(_FakeClient):
        def post(self, url, headers=None, json=None):
            return _FailResponse()

    monkeypatch.setattr(httpx, "Client", _FailClient)
    fb_res = client.post(
        "/api/assistant/chat",
        headers={"X-Gemini-Api-Key": "AQ.fake-unit-test-key"},
        json={"message": "hi"},
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["mode"] == "built-in-assistant"
    assert "HTTP 503" in fb_res.json().get("fallback_reason", "")


def test_offline_copilot_greeting_salary_10_questions_and_job_filter(tmp_path: Path, monkeypatch):
    from app.jobs_fetcher import is_bpharm_healthcare_relevant

    assert is_bpharm_healthcare_relevant("HR Advisor") is False
    assert is_bpharm_healthcare_relevant("Principal Engineer II") is False
    assert is_bpharm_healthcare_relevant("Clinical Data Coordinator") is True
    assert is_bpharm_healthcare_relevant("Medical Coding Trainee") is True

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    hi_res = client.post("/api/assistant/chat", json={"message": "hi"})
    assert hi_res.status_code == 200
    assert "Try asking" in hi_res.json()["reply"]
    assert "Principal Engineer" not in hi_res.json()["reply"]

    sal_res = client.post(
        "/api/assistant/chat",
        json={"message": "I am 1 Year experienced i need a 50k salary companines in chennai"},
    )
    assert sal_res.status_code == 200
    sal_text = sal_res.json()["reply"]
    assert "50,000" in sal_text
    assert "Chennai" in sal_text
    assert "IQVIA" in sal_text
    assert "AAPC CPC" in sal_text

    q_res = client.post("/api/assistant/chat", json={"message": "give me a 10 interview questions"})
    assert q_res.status_code == 200
    q_text = q_res.json()["reply"]
    assert "Top 10 " in q_text
    assert "10. **Q" in q_text


def test_ecare_internshala_parsers_medical_coding_filter_and_ui_cleanups(tmp_path: Path):
    import httpx
    import app.jobs_fetcher as jobs_fetcher

    ecare_html = """
    <html><body>
      <a class="awsm-job-item" href="https://www.ecareindia.com/careers/?awsm_job_openings=trainee-rcm">
        Trainee – RCM (Non-Voice Process) Billing Operations Chennai More Details
      </a>
      <a class="awsm-job-item" href="https://www.ecareindia.com/careers/?awsm_job_openings=telecallers">
        Executive – Business Development (Tele callers) Support Chennai More Details
      </a>
    </body></html>
    """
    insh_html = """
    <html><body>
      <div class="individual_internship">
        <a class="job-title-href" href="/job/detail/medical-coding-job-in-chennai-123">Medical Coding Executive</a>
        <p class="company-name">Acme Coding Labs</p>
        <div class="locations">Chennai</div>
      </div>
      <div class="individual_internship">
        <a class="job-title-href" href="/job/detail/coding-and-robotics-educator-in-haryana-456">Coding And Robotics Educator</a>
        <p class="company-name">School Corp</p>
        <div class="locations">Gurgaon</div>
      </div>
    </body></html>
    """

    class _FakeResp:
        def __init__(self, text: str):
            self.status_code = 200
            self.text = text

    class _FakeClient:
        def get(self, url):
            return _FakeResp(ecare_html if "ecareindia" in url else insh_html)

    ec_jobs = jobs_fetcher._fetch_ecare_openings({"id": "ecare-india", "name": "e-Care India Pvt Ltd"}, client=_FakeClient())
    assert len(ec_jobs) == 1
    assert ec_jobs[0]["title"] == "Trainee – RCM (Non-Voice Process)"
    assert ec_jobs[0]["city"] == "Chennai"

    insh_jobs = jobs_fetcher._fetch_internshala_openings(city="", client=_FakeClient())
    assert len(insh_jobs) == 1
    assert insh_jobs[0]["title"] == "Medical Coding Executive"
    assert insh_jobs[0]["domain"] == "medical-coding"

    # Snapshot + Medical Coding filter must return > 0 relevant jobs
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)
    mc_res = client.get("/api/jobs", params={"domain": "medical-coding"})
    assert mc_res.status_code == 200
    mc = mc_res.json()
    assert mc["count"] >= 1
    assert all(j["match_score"] >= 50 for j in mc["jobs"])

    # Verify index.html no longer shows Target base sidebar line & app.js handles hub objects cleanly
    home_html = client.get("/").text
    assert "sidebar-city" not in home_html
    assert "Target base:" not in home_html
    js_text = client.get("/static/app.js").text
    assert "place?.city" in js_text





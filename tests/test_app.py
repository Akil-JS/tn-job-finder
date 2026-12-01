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
    assert "Nanjundeshwari" in reset_res.json()["name"]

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


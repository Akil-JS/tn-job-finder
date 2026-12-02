"""Excel (.xlsx), CSV, and tailored cover letter / application message generator."""

from __future__ import annotations

import csv
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

try:
    from docx import Document
    from docx.shared import Pt
except ImportError:  # pragma: no cover
    Document = None
    Pt = None

from app.resume_parser import ResumeProfile


def build_companies_csv(companies: list[dict]) -> bytes:
    """Export filtered companies to UTF-8 BOM CSV for Excel compatibility."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Company Name",
            "Match %",
            "Domain",
            "Tamil Nadu Cities",
            "Area / Campus",
            "Target Roles",
            "Fresher Friendly",
            "Matched Skills",
            "Match Reason",
            "Careers / Apply URL",
            "Official Website",
            "Naukri Search URL",
            "Indeed Search URL",
            "Notes",
        ]
    )
    for c in companies:
        portals = c.get("job_portal_links") or {}
        writer.writerow(
            [
                c.get("name", ""),
                c.get("match_score", ""),
                c.get("domain_label", c.get("domain", "")),
                ", ".join(c.get("cities", [])),
                c.get("address_area", ""),
                ", ".join(c.get("target_roles", [])),
                "Yes" if c.get("fresher_friendly") else "Experienced",
                ", ".join(c.get("matched_skills", [])),
                c.get("match_reason", ""),
                c.get("careers_url", ""),
                c.get("website", ""),
                portals.get("naukri", ""),
                portals.get("indeed", ""),
                c.get("notes", ""),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


def build_applications_csv(applications: list[dict]) -> bytes:
    """Export job application tracker entries to UTF-8 BOM CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Company",
            "City",
            "Role",
            "Status",
            "Applied Date",
            "Follow-Up Date",
            "Apply URL",
            "HR / Contact Info",
            "Notes",
            "Last Updated",
        ]
    )
    for a in applications:
        writer.writerow(
            [
                a.get("company_name", ""),
                a.get("city", ""),
                a.get("role", ""),
                a.get("status", ""),
                a.get("applied_date", ""),
                a.get("follow_up_date", ""),
                a.get("apply_url", ""),
                a.get("contact_info", ""),
                a.get("notes", ""),
                a.get("updated_at", ""),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


def _style_header(ws, fill_hex: str = "0F4C5C") -> None:
    header_fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"


def _autofit_columns(ws, max_width: int = 46) -> None:
    for col_idx, col_cells in enumerate(ws.columns, start=1):
        lengths = [len(str(c.value or "")) for c in col_cells]
        width = min(max(lengths, default=12) + 3, max_width)
        ws.column_dimensions[get_column_letter(col_idx)].width = max(12, width)


def build_workbook_xlsx(
    companies: list[dict],
    applications: list[dict],
    profile: ResumeProfile,
    open_jobs: list[dict] | None = None,
) -> bytes:
    """Create a multi-sheet styled Excel workbook with clickable apply links."""
    wb = Workbook()

    # Sheet 1: Matched Tamil Nadu Companies
    ws1 = wb.active
    ws1.title = "TN Matched Companies"
    ws1.append(
        [
            "Company Name",
            "Match %",
            "Domain",
            "Cities (TN)",
            "Area / Campus",
            "Target Roles",
            "Fresher Friendly",
            "Matched Skills",
            "Careers / Apply Link",
            "Website",
            "Notes",
        ]
    )
    for idx, c in enumerate(companies, start=2):
        ws1.append(
            [
                c.get("name", ""),
                c.get("match_score", 0),
                c.get("domain_label", ""),
                ", ".join(c.get("cities", [])),
                c.get("address_area", ""),
                ", ".join(c.get("target_roles", [])),
                "Yes" if c.get("fresher_friendly") else "Experienced",
                ", ".join(c.get("matched_skills", [])),
                c.get("careers_url", ""),
                c.get("website", ""),
                c.get("notes", ""),
            ]
        )
        careers = c.get("careers_url", "")
        if careers.startswith("http"):
            cell = ws1.cell(row=idx, column=9)
            cell.hyperlink = careers
            cell.font = Font(color="0563C1", underline="single")
        site = c.get("website", "")
        if site.startswith("http"):
            cell_s = ws1.cell(row=idx, column=10)
            cell_s.hyperlink = site
            cell_s.font = Font(color="0563C1", underline="single")
    _style_header(ws1)
    _autofit_columns(ws1)

    # Sheet 2: Application Tracker
    ws2 = wb.create_sheet("Application Tracker")
    ws2.append(["Company", "City", "Role", "Status", "Applied Date", "Follow-Up Date", "Apply URL", "Contact Info", "Notes"])
    for idx, a in enumerate(applications, start=2):
        ws2.append(
            [
                a.get("company_name", ""),
                a.get("city", ""),
                a.get("role", ""),
                a.get("status", ""),
                a.get("applied_date", ""),
                a.get("follow_up_date", ""),
                a.get("apply_url", ""),
                a.get("contact_info", ""),
                a.get("notes", ""),
            ]
        )
        url = a.get("apply_url", "")
        if url.startswith("http"):
            cell = ws2.cell(row=idx, column=7)
            cell.hyperlink = url
            cell.font = Font(color="0563C1", underline="single")
    _style_header(ws2, fill_hex="1B4332")
    _autofit_columns(ws2)

    # Sheet 3: Candidate Profile
    ws3 = wb.create_sheet("Candidate Profile")
    ws3.append(["Field", "Details"])
    rows = [
        ("Candidate Name", profile.name),
        ("Headline", profile.headline),
        ("Email", profile.email),
        ("Phone", profile.phone),
        ("Address", profile.address),
        ("Native / Preferred Hub", profile.preferred_city),
        ("Experience Level", profile.experience_level),
        ("Key Skills", ", ".join(profile.skills)),
        ("Education", " | ".join(profile.education)),
        ("Training", " | ".join(profile.training)),
        ("Source Resume", profile.source_file),
        ("Export Generated", datetime.now().strftime("%Y-%m-%d %H:%M")),
    ]
    for k, v in rows:
        ws3.append([k, v])
    _style_header(ws3, fill_hex="3D348B")
    _autofit_columns(ws3, max_width=70)

    if open_jobs:
        ws4 = wb.create_sheet("Open Job Postings")
        ws4.append(["Job Title", "Company", "City", "Location", "Match %", "Fresher Fit", "Source", "Direct Apply Link"])
        for idx, job in enumerate(open_jobs, start=2):
            ws4.append(
                [
                    job.get("title", ""),
                    job.get("company_name", ""),
                    job.get("city", ""),
                    job.get("location", ""),
                    job.get("match_score", 0),
                    job.get("fresher_fit", ""),
                    job.get("source_ats", ""),
                    job.get("apply_url", ""),
                ]
            )
            url = job.get("apply_url", "")
            if url.startswith("http"):
                cell = ws4.cell(row=idx, column=8)
                cell.hyperlink = url
                cell.font = Font(color="0563C1", underline="single")
        _style_header(ws4, fill_hex="0D5C63")
        _autofit_columns(ws4)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def generate_cover_letter(
    profile: ResumeProfile,
    company_name: str,
    city: str,
    role: str,
    domain: str = "medical-coding",
) -> dict[str, str]:
    """Generate tailored email subject, cover letter email body, and short HR note."""
    role_clean = role.strip() or "Medical Coding Trainee"
    city_clean = city.strip() or "Chennai"
    skills_str = ", ".join(profile.skills[:6]) or "ICD-10, CPT, HCPCS, medical terminology, and clinical documentation review"
    edu_str = profile.education[0] if profile.education else "Bachelor of Pharmacy (B.Pharm)"
    training_str = (
        profile.training[0]
        if profile.training
        else "Advanced Medical Coding Training at Thoughtflows Medical Coding Academy"
    )

    if domain == "pharma-clinical":
        focus_para = (
            f"As a {edu_str} graduate with strong grounding in pharmacology, dosage forms, and research "
            f"documentation, I am eager to contribute to {company_name}'s {city_clean} team in {role_clean}. "
            f"My academic project on antidiabetic activity strengthened my analytical, documentation, and data review discipline."
        )
    elif domain == "hospitals-diagnostics":
        focus_para = (
            f"With my {edu_str} background combined with {training_str}, I bring both medication knowledge and "
            f"clinical coding familiarity ({skills_str}) to support {company_name}'s {city_clean} healthcare operations."
        )
    else:
        focus_para = (
            f"With a {edu_str} degree and {training_str}, I have built hands-on familiarity with ICD-10, CPT, "
            f"and HCPCS coding systems, human anatomy and physiology, clinical documentation review, and healthcare data confidentiality. "
            f"I am keen to join {company_name} in {city_clean} as a {role_clean} and deliver high coding accuracy and compliance."
        )

    subject = f"Application for {role_clean} ({city_clean}) — {profile.name} | B.Pharm & Medical Coding"

    email_body = (
        f"Dear Hiring Team at {company_name},\n\n"
        f"I am writing to express my strong interest in the {role_clean} opportunity at {company_name} "
        f"in {city_clean}, Tamil Nadu.\n\n"
        f"{focus_para}\n\n"
        f"Key Highlights:\n"
        f"• Qualification: {edu_str}\n"
        f"• Specialized Training: {training_str}\n"
        f"• Core Competencies: {skills_str}\n"
        f"• Languages: Tamil, English | Ready to relocate or join immediately in {city_clean}\n\n"
        f"I have attached my updated resume for your review and would welcome the opportunity to attend "
        f"an interview or coding assessment.\n\n"
        f"Warm regards,\n"
        f"{profile.name}\n"
        f"Phone: {profile.phone or '[Your Phone Number]'}\n"
        f"Email: {profile.email or '[Your Email]'}\n"
        f"Location: {profile.address or 'Tamil Nadu, India'}"
    )

    short_message = (
        f"Hello HR Team, I am {profile.name} (B.Pharm graduate, trained in ICD-10/CPT/HCPCS medical coding "
        f"at Thoughtflows Medical Coding Academy). I am interested in {role_clean} openings at {company_name} "
        f"in {city_clean}, TN. Available to join immediately — Phone: {profile.phone or '[Your Phone Number]'}, "
        f"Email: {profile.email or '[Your Email]'}."
    )

    return {
        "subject": subject,
        "email_body": email_body,
        "short_message": short_message,
    }


def build_cover_letter_docx(
    profile: ResumeProfile,
    company_name: str,
    city: str,
    role: str,
    domain: str = "medical-coding",
    tailored_objective: str = "",
    tailored_bullets: list[str] | None = None,
) -> bytes:
    """Create a formatted .docx tailored Cover Letter & Application Kit."""
    if Document is None:
        raise RuntimeError("python-docx is required for .docx export")

    kit = generate_cover_letter(profile, company_name, city, role, domain)
    doc = Document()

    header = doc.add_heading(profile.name, level=1)
    if header.runs and Pt is not None:
        header.runs[0].font.size = Pt(16)

    contact_parts = [p for p in (profile.headline, profile.phone, profile.email, profile.address or city) if p]
    doc.add_paragraph(" | ".join(contact_parts))
    doc.add_paragraph(f"Date: {datetime.now().strftime('%d %B %Y')}")
    doc.add_paragraph(f"To: Hiring Team, {company_name} ({city}, Tamil Nadu)")
    doc.add_paragraph(f"Subject: {kit['subject']}")

    if tailored_objective:
        doc.add_heading("Tailored Career Objective", level=2)
        doc.add_paragraph(tailored_objective)

    doc.add_heading("Application Letter", level=2)
    for para in kit["email_body"].split("\n\n"):
        doc.add_paragraph(para)

    if tailored_bullets:
        doc.add_heading("Role-Aligned Highlights", level=2)
        for bullet in tailored_bullets:
            doc.add_paragraph(bullet, style="List Bullet")

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()

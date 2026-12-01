"""Resume parser and candidate-to-company match scoring."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

from pypdf import PdfReader

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None

try:
    import docx  # python-docx
except ImportError:  # pragma: no cover
    docx = None


DEFAULT_RESUME_PATH = Path(r"D:\NEW Downloads\Nanjundeshwari_G_Resume.pdf")

SKILL_CATALOG: dict[str, list[str]] = {
    "ICD-10": ["icd-10", "icd 10", "icd10"],
    "CPT": ["cpt"],
    "HCPCS": ["hcpcs"],
    "Medical Coding": ["medical coding", "medical coder", "coding trainee", "coding concepts", "coding systems"],
    "Medical Terminology": ["medical terminology", "medical terms"],
    "Anatomy & Physiology": ["anatomy", "physiology"],
    "Clinical Documentation": ["clinical documentation", "documentation review", "research documentation"],
    "Healthcare Compliance": ["code accuracy", "compliance", "confidentiality", "healthcare data"],
    "RCM & Medical Billing": ["rcm", "revenue cycle", "ar ", "accounts receivable", "medical billing", "claims"],
    "Pharmacy (B.Pharm)": ["b.pharm", "bachelor of pharmacy", "pharmacy", "medicines", "dosage forms"],
    "Pharmacovigilance": ["pharmacovigilance", "drug safety", "icsr", "meddra"],
    "Clinical Research": ["clinical research", "clinical trial", "cro", "bio-analytical", "bioequivalence"],
    "Pharma QA / QC": ["quality assurance", "quality control", "pharma", "formulation", "api", "regulatory"],
    "Research & Data Analysis": ["data analysis", "collected and analyzed", "research", "observation"],
    "Hospital & Diagnostics": ["hospital", "diagnostic", "pathology", "patient care", "healthcare"],
}

TN_CITY_TOKENS = [
    "chennai", "coimbatore", "salem", "madurai", "trichy", "tiruchirappalli",
    "hosur", "erode", "vellore", "tirunelveli", "mettur", "namakkal",
    "ranipet", "thanjavur", "thoothukudi", "tuticorin", "karur", "tiruppur",
    "dindigul", "krishnagiri", "dharmapuri", "cuddalore", "kanchipuram",
    "chengalpattu", "tamil nadu",
]


@dataclass
class ResumeProfile:
    name: str
    headline: str
    email: str
    phone: str
    address: str
    preferred_city: str
    education: list[str] = field(default_factory=list)
    training: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    experience_level: str = "Fresher / Trainee"
    summary: str = ""
    source_file: str = ""
    updated_at: str = ""
    raw_text: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def extract_text_from_file(file_path: Path) -> str:
    """Extract plain text from a PDF, DOCX, or TXT resume file."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        if fitz is not None:
            with fitz.open(str(file_path)) as pdf_doc:
                pages = [page.get_text("text") or "" for page in pdf_doc]
            text = "\n".join(pages).strip()
            if text:
                return text
        reader = PdfReader(str(file_path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()
    if suffix == ".docx":
        if docx is None:
            raise RuntimeError("python-docx is required to parse .docx resumes")
        document = docx.Document(str(file_path))
        parts = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts).strip()
    return file_path.read_text(encoding="utf-8", errors="ignore").strip()


def _clean_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        cleaned = re.sub(r"[\u200b-\u200d\ufeff]", "", raw)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def parse_resume_text(text: str, source_file: str = "", updated_at: str = "") -> ResumeProfile:
    """Parse structured candidate attributes from resume plain text."""
    lines = _clean_lines(text)
    lower = re.sub(r"\s+", " ", text.lower())

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    email = email_match.group(0) if email_match else ""

    phone_match = re.search(r"(?:\+91[-\s]?)?[6-9]\d{4}[-\s]?\d{5}", text)
    phone = phone_match.group(0) if phone_match else ""

    # Detect candidate name (first short non-header line)
    skip_prefixes = (
        "reference", "name:", "emp id", "designation", "company", "contact", "phone",
        "email", "address", "career objective", "objective", "summary", "profile",
        "technical skills", "professional skills", "education", "experience", "resume", "curriculum vitae",
    )
    name = "Candidate"
    headline = "Healthcare / Life Sciences Candidate"
    for idx, line in enumerate(lines[:12]):
        low = line.lower()
        if any(low.startswith(p) for p in skip_prefixes):
            continue
        if "@" in line or re.search(r"\d{5}", line):
            continue
        if len(line.split()) in (1, 2, 3, 4) and len(line) <= 45:
            name = line.title() if line.isupper() else line
            if idx + 1 < len(lines):
                next_line = lines[idx + 1]
                if not any(next_line.lower().startswith(p) for p in skip_prefixes) and len(next_line) <= 80:
                    headline = next_line
            break

    # Extract address / preferred city
    address = ""
    for i, line in enumerate(lines):
        if line.lower() == "address" and i + 1 < len(lines):
            addr_parts = [lines[i + 1]]
            if i + 2 < len(lines) and re.fullmatch(r"\d{6}", lines[i + 2]):
                addr_parts.append(lines[i + 2])
            address = " ".join(addr_parts)
            break
    if not address:
        pin_line = next((ln for ln in lines if re.search(r"\b6\d{5}\b", ln)), "")
        address = pin_line

    preferred_city = "Salem"
    addr_lower = (address or lower).lower()
    for city in TN_CITY_TOKENS:
        if city in addr_lower and city != "tamil nadu":
            preferred_city = "Trichy" if city == "tiruchirappalli" else city.title()
            break

    # Extract skills matching our domain catalog + resume bullet points
    matched_skills: list[str] = []
    for canonical, patterns in SKILL_CATALOG.items():
        if any(p in lower for p in patterns):
            matched_skills.append(canonical)

    # Extract education entries
    education: list[str] = []
    for i, line in enumerate(lines):
        low = line.lower()
        if (
            any(low.startswith(deg) for deg in ("bachelor of pharmacy", "b.pharm", "m.pharm", "b.sc", "m.sc", "class xii", "class x", "sslc", "hsc"))
            and not low.startswith("b.pharm graduate")
            and not line.endswith(",")
        ):
            entry = line
            if i + 1 < len(lines) and len(lines[i + 1]) <= 70 and not lines[i + 1].lower().startswith(("class ", "project", "coding")):
                entry = f"{line} — {lines[i + 1]}"
                if i + 2 < len(lines) and any(tok in lines[i + 2].lower() for tok in ("cgpa", "%", "gpa")):
                    entry = f"{entry} ({lines[i + 2]})"
            education.append(entry)

    # Extract training entries
    training: list[str] = []
    for i, line in enumerate(lines):
        low = line.lower()
        if (
            "training" in low
            and "academy" not in low
            and len(line) < 70
            and low != "medical coding training"
            and line[0].isupper()
            and not line.endswith(",")
            and not low.startswith(("completed", "b.pharm"))
        ):
            entry = line
            if i + 1 < len(lines) and len(lines[i + 1]) < 70 and not lines[i + 1].startswith("●"):
                entry = f"{line} ({lines[i + 1]})"
            training.append(entry)

    is_fresher = any(k in lower for k in ("trainee", "begin a career", "fresher", "graduate", "2024"))
    experience_level = "Fresher / Trainee" if is_fresher else "Experienced"

    # Build normalized search keywords
    keywords = sorted({s.lower() for s in matched_skills})
    for extra in ("icd-10", "cpt", "hcpcs", "b.pharm", "medical coding", "pharmacy", "healthcare"):
        if extra in lower and extra not in keywords:
            keywords.append(extra)

    summary = ""
    for i, line in enumerate(lines):
        if line == headline and i + 1 < len(lines):
            summary_parts = []
            for follow in lines[i + 1 : i + 5]:
                if follow.lower().startswith(("reference", "contact", "career objective", "technical skills")):
                    break
                summary_parts.append(follow)
            summary = " ".join(summary_parts)
            break

    return ResumeProfile(
        name=name,
        headline=headline,
        email=email,
        phone=phone,
        address=address,
        preferred_city=preferred_city,
        education=education[:5],
        training=training[:4],
        skills=matched_skills,
        keywords=keywords,
        experience_level=experience_level,
        summary=summary,
        source_file=source_file,
        updated_at=updated_at or datetime.now().isoformat(timespec="seconds"),
        raw_text=text,
    )


def load_resume_from_file(file_path: Path) -> ResumeProfile:
    """Read and parse a resume file from disk."""
    text = extract_text_from_file(file_path)
    mtime = datetime.fromtimestamp(file_path.stat().st_mtime).isoformat(timespec="seconds")
    return parse_resume_text(text, source_file=str(file_path), updated_at=mtime)


def get_default_profile(cache_path: Path) -> ResumeProfile:
    """Load saved profile, local resume PDF, env profile, or PII-free starter template."""
    if cache_path.exists():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return ResumeProfile(**data)
    if DEFAULT_RESUME_PATH.exists():
        profile = load_resume_from_file(DEFAULT_RESUME_PATH)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")
        return profile
    env_profile = os.environ.get("CANDIDATE_PROFILE_JSON", "").strip()
    if env_profile:
        try:
            data = json.loads(env_profile)
            return ResumeProfile(**data)
        except Exception:
            pass
    # PII-free fallback template for cloud deployments until a resume is uploaded in UI
    fallback_text = (
        "Candidate Profile\n"
        "Medical Coding Trainee | Pharmacy Graduate\n"
        "B.Pharm graduate with advanced medical coding training, knowledge of ICD-10, CPT, HCPCS, "
        "anatomy, physiology, and medical terminology.\n"
        "Address: Mettur / Salem, Tamil Nadu - 636303\n"
        "Bachelor of Pharmacy | 2019 - 2024\n"
        "Advanced Medical Coding Training\n"
    )
    return parse_resume_text(fallback_text, source_file="Starter Medical Coding Template (Upload resume in UI)")


def save_profile(profile: ResumeProfile, cache_path: Path) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")


def score_company(profile: ResumeProfile, company: dict, selected_city: str = "") -> tuple[int, list[str], str]:
    """Compute a 0-100 relevance score, matched skills, and short rationale."""
    profile_skills = set(profile.skills)
    profile_text = (profile.raw_text + " " + profile.headline + " " + " ".join(profile.skills)).lower()

    company_skills: Iterable[str] = company.get("skills_keywords", [])
    company_blob = " ".join(
        [
            company.get("name", ""),
            company.get("domain", ""),
            company.get("domain_label", ""),
            company.get("notes", ""),
            " ".join(company.get("target_roles", [])),
            " ".join(company_skills),
        ]
    ).lower()

    matched: list[str] = []
    for skill in profile_skills:
        patterns = SKILL_CATALOG.get(skill, [skill.lower()])
        if any(p.strip() in company_blob for p in patterns) or skill.lower() in company_blob:
            matched.append(skill)

    # Check direct keyword tokens from company skills against resume text
    for kw in company_skills:
        kw_low = kw.lower()
        if kw_low in profile_text and kw not in matched:
            matched.append(kw)

    score = 32  # Baseline for Tamil Nadu life-sciences/healthcare employer

    # Domain alignment
    domain = company.get("domain", "")
    has_coding = "Medical Coding" in profile_skills or "ICD-10" in profile_skills
    has_pharma = "Pharmacy (B.Pharm)" in profile_skills

    if domain == "medical-coding" and has_coding:
        score += 32
    elif domain == "pharma-clinical" and has_pharma:
        score += 24
    elif domain == "it-bpm-healthcare" and (has_coding or has_pharma):
        score += 22
    elif domain == "hospitals-diagnostics" and has_pharma:
        score += 18

    # Skill overlap bonus (up to +26)
    score += min(26, len(matched) * 6)

    # Fresher / Trainee alignment
    if profile.experience_level.startswith("Fresher") and company.get("fresher_friendly"):
        score += 8

    # Proximity / chosen city bonus
    company_cities = [c.lower() for c in company.get("cities", [])]
    if selected_city and selected_city.lower() in company_cities:
        score += 4
    elif profile.preferred_city and profile.preferred_city.lower() in company_cities:
        score += 4

    final_score = max(15, min(99, score))

    reasons = []
    if matched:
        reasons.append(f"Matches {', '.join(matched[:4])}")
    if company.get("fresher_friendly") and profile.experience_level.startswith("Fresher"):
        reasons.append("hires B.Pharm / coding trainees")
    if profile.preferred_city and profile.preferred_city.lower() in company_cities:
        reasons.append(f"near native hub ({profile.preferred_city})")
    elif company_cities:
        reasons.append(f"active in {', '.join(c.title() for c in company_cities[:3])}")

    return final_score, matched[:8], "; ".join(reasons) if reasons else "Tamil Nadu healthcare/life-sciences employer"

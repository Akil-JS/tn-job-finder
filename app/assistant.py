"""Job Fit Analyzer, B.Pharm & Medical Coding Prep Bank, Follow-up Alerts, and Gemini AI Copilot."""

from __future__ import annotations

import os
import re
from datetime import date, datetime

import httpx

from app.exporter import generate_cover_letter
from app.resume_parser import ResumeProfile, SKILL_CATALOG

INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
DEFAULT_GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-4-hydrogen")

BPHARM_TRACKS: dict[str, str] = {
    "all": "All B.Pharm & Healthcare Careers in Tamil Nadu",
    "medical-coding": "Medical Coding & US Healthcare RCM (ICD-10, CPT, HCPCS)",
    "pharmacovigilance": "Pharmacovigilance, Drug Safety & ICSR Processing",
    "qa-qc-pharma": "Pharma Manufacturing QA / QC, Analytical & Regulatory Affairs",
    "clinical-research": "Clinical Research, CDM & Clinical Trial Coordinator",
    "hospital-clinical": "Hospital / Clinical Pharmacist, MRD Coding & TNPSC/MRB Prep",
}

JD_KEYWORDS: dict[str, list[str]] = {
    "ICD-10-CM / ICD-10": ["icd-10", "icd 10", "icd10", "icd-10-cm", "icd-10-pcs"],
    "CPT Coding": ["cpt", "cpt-4", "e/m", "evaluation and management", "surgery coding"],
    "HCPCS Level II": ["hcpcs"],
    "HCC / Risk Adjustment": ["hcc", "risk adjustment", "mra", "medicare advantage"],
    "DRG / Inpatient Coding": ["drg", "ms-drg", "inpatient coding", "ipdrg"],
    "Medical Terminology": ["medical terminology", "anatomy", "physiology"],
    "RCM & Claims / AR": ["rcm", "revenue cycle", "claims", "denials", "accounts receivable", "medical billing"],
    "HIPAA & Compliance": ["hipaa", "confidentiality", "compliance", "audit", "code accuracy"],
    "B.Pharm / Life Sciences": ["b.pharm", "pharmacy", "life sciences", "life science", "pharma", "allied health"],
    "Pharmacovigilance / ICSR": ["pharmacovigilance", "drug safety", "icsr", "meddra", "argus"],
    "Clinical Research / CDM": ["clinical research", "clinical trial", "cdm", "clinical data", "gcp", "cro"],
    "Pharma QA / QC & GMP": ["gmp", "cgmp", "alcoa", "capa", "oos", "oot", "hplc", "quality control", "quality assurance", "regulatory affairs"],
    "AAPC CPC / AHIMA CCS": ["cpc", "aapc", "ahima", "ccs", "cca", "certified professional coder"],
}


def _pattern_in_text(pattern: str, text: str) -> bool:
    clean = pattern.strip()
    if len(clean) <= 5 and clean.isalnum():
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(clean)}(?![a-z0-9])", text))
    return clean in text


INTERVIEW_BANK: dict[str, list[dict[str, str]]] = {
    "medical-coding": [
        {
            "question": "What is the difference between ICD-10-CM, CPT, and HCPCS?",
            "answer": "ICD-10-CM reports patient diagnoses/conditions (why care was given), CPT reports physician medical, surgical, and diagnostic procedures/services, and HCPCS Level II covers medical supplies, ambulance services, DME, and infused/administered drugs (J-codes).",
            "tip": "Emphasize how B.Pharm drug knowledge helps link pharmacology and injectable medications to accurate J-codes and diagnosis specificity.",
        },
        {
            "question": "Why are B.Pharm graduates strong candidates for Medical Coding?",
            "answer": "B.Pharm builds four years of anatomy, physiology, pathophysiology, pharmacology, dosage regimens, and clinical terminology—allowing trainees to read physician charts, discharge summaries, and drug-diagnosis relationships faster and more accurately.",
            "tip": "Tie your pharmacy background to ICD-10-CM accuracy and HIPAA/data confidentiality.",
        },
        {
            "question": "What is Revenue Cycle Management (RCM) and how does coding prevent denials?",
            "answer": "RCM covers patient eligibility, clinical documentation, medical coding, charge capture, claim submission, and AR/denial management. Linking the right ICD-10-CM diagnosis to the CPT procedure proves medical necessity so payers approve claims on the first pass.",
            "tip": "Mention attention to detail and code audit compliance.",
        },
        {
            "question": "What should a coder do if clinical documentation is ambiguous?",
            "answer": "Never assume or invent a diagnosis. Apply official ICD-10 guidelines and raise a compliant provider query or clarification flag to protect audit integrity.",
            "tip": "Compliance always beats raw speed in fresher assessments.",
        },
        {
            "question": "Explain principal diagnosis vs secondary comorbidities in IP-DRG / Hospital coding.",
            "answer": "The principal diagnosis is the condition established after study to be chiefly responsible for admitting the patient to the hospital, whereas comorbidities/complications (CC/MCC) coexist at admission or develop later and impact severity and length of stay.",
            "tip": "Show you understand how accurate secondary coding reflects true clinical complexity.",
        },
        {
            "question": "What is HCC (Risk Adjustment) coding and why is pharmacology knowledge helpful?",
            "answer": "Hierarchical Condition Category (HCC) coding captures chronic diseases (like diabetes with complications, CKD, COPD, heart failure) yearly for Medicare Advantage risk scoring. B.Pharm drug knowledge helps cross-check medications against untreated/undocumented chronic conditions (MEAT criteria: Monitor, Evaluate, Assess, Treat).",
            "tip": "Great talking point for Optum, Episource, Omega, CorroHealth, and Sagility.",
        },
    ],
    "pharma-clinical": [
        {
            "question": "What are the 4 minimum mandatory elements of a valid ICSR in Pharmacovigilance?",
            "answer": "Every valid Individual Case Safety Report requires: (1) an identifiable patient (initials, age, or gender), (2) an identifiable reporter, (3) a suspect medicinal product/drug, and (4) at least one suspected adverse drug reaction (ADR).",
            "tip": "Also be ready to explain Seriousness criteria (Death, Life-threatening, Hospitalization, Disability, Congenital anomaly, Medically important).",
        },
        {
            "question": "What is MedDRA and how is it organized?",
            "answer": "MedDRA (Medical Dictionary for Regulatory Activities) is a standardized medical terminology used to code adverse events and medical history across 5 levels: SOC (System Organ Class) -> HLGT -> HLT -> PT (Preferred Term) -> LLT (Lowest Level Term).",
            "tip": "Note that PV Associates usually select the LLT matching verbatim chart text, which maps up automatically to PT and SOC.",
        },
        {
            "question": "Explain Dechallenge and Rechallenge in causality assessment.",
            "answer": "Positive dechallenge occurs when an ADR stops or improves after discontinuing the suspect drug. Positive rechallenge occurs if the ADR returns when the drug is re-administered under medical supervision—strengthening causal association.",
            "tip": "Useful for Accenture, IQVIA, ICON, Cognizant, TCS, and Labcorp PV interviews in Chennai.",
        },
        {
            "question": "Walk through your B.Pharm final-year project.",
            "answer": "Summarize your objective, literature survey, experimental protocol, analytical observations, statistical summary, and final conclusion clearly—highlighting accuracy and scientific documentation.",
            "tip": "Connect experimental recording discipline to clinical trial Case Report Form (CRF) and GCP documentation.",
        },
        {
            "question": "What is the difference between an Adverse Event (AE), Adverse Drug Reaction (ADR), and Serious Adverse Event (SAE)?",
            "answer": "An AE is any untoward medical occurrence in a patient after taking a medicine (not necessarily caused by it); an ADR implies at least a reasonable causal relationship between drug and reaction; an SAE meets one of the regulatory seriousness outcomes such as hospitalization, life-threatening risk, disability, or death.",
            "tip": "Key foundational distinction tested in IQVIA, ICON, Accenture, and Cognizant interviews.",
        },
        {
            "question": "What is ICH-GCP and what role does Informed Consent play in Clinical Research?",
            "answer": "ICH-GCP is an international ethical and scientific quality standard for designing, conducting, recording, and reporting human trials. Informed Consent ensures subjects voluntarily confirm willingness after understanding trial risks, benefits, and confidentiality.",
            "tip": "Useful for CRO / Clinical Research Coordinator roles at KMCH, SRMC, CMC Vellore, ICON, and IQVIA.",
        },
    ],
    "qa-qc-pharma": [
        {
            "question": "What are the key differences between QA, QC, and Regulatory Affairs?",
            "answer": "Quality Assurance (QA) is process-driven and prevents defects through SOPs, line clearance, BMR/BPR review, deviations, CAPA, and GMP audits. Quality Control (QC) is laboratory testing (assay, dissolution, disintegration, HPLC, GC, stability) of raw materials, in-process samples, and finished goods. Regulatory Affairs compiles CTD/ACTD dossiers for CDSCO/USFDA/EMA approvals.",
            "tip": "Mention key TN pharma employers like Caplin Point, Orchid Pharma, Piramal, Solara, Apex, Fourrts, and Micro Labs.",
        },
        {
            "question": "What does ALCOA+ stand for in Pharma Data Integrity?",
            "answer": "Attributable, Legible, Contemporaneous, Original, Accurate — plus Complete, Consistent, Enduring, and Available. Every GMP logbook or chromatography entry must trace to a specific person, timestamp, and verified raw record.",
            "tip": "One of the most frequently asked GMP interview questions for B.Pharm QA/QC freshers.",
        },
        {
            "question": "Differentiate between OOS, OOT, Deviation, and CAPA.",
            "answer": "OOS (Out of Specification) is a lab test failing regulatory limits; OOT (Out of Trend) is still within specification but deviates from historical trend/stability behavior; a Deviation is any departure from an approved SOP or batch record; CAPA (Corrective and Preventive Action) investigates root cause to stop recurrence.",
            "tip": "Always say Lab Phase I investigation precedes Phase II manufacturing investigation in OOS.",
        },
    ],
    "hospitals-diagnostics": [
        {
            "question": "What safety checks must a Hospital Pharmacist perform before dispensing?",
            "answer": "Verify right patient, drug name (watching Look-Alike Sound-Alike / LASA drugs), strength, dosage form, route, frequency, allergies, potential drug-drug interactions, pregnancy/renal dose cautions, and clear patient counseling.",
            "tip": "Mention cold-chain compliance (2-8°C for insulin/vaccines) and Schedule H/H1/X prescription retention rules.",
        },
        {
            "question": "How do hospital Medical Records (MRD) and Insurance Billing desks use ICD-10?",
            "answer": "Hospital MRD and TPA desks assign standardized ICD-10 diagnosis codes to discharge summaries and inpatient/outpatient records for government schemes (CMCHIS/PMJAY), private insurance claim clearance, and clinical audits.",
            "tip": "Highlight the dual advantage of B.Pharm medication fluency plus ICD-10/CPT coding training.",
        },
    ],
    "hr-fresher": [
        {
            "question": "Tell me about yourself (60-second B.Pharm fresher pitch).",
            "answer": "I am a recent B.Pharm graduate with hands-on pharmacy, pharmacology, and healthcare documentation training alongside ICD-10, CPT, and HCPCS medical coding skills. During my degree and project work, I built strong accuracy and scientific documentation habits, and I am ready to relocate across Tamil Nadu and contribute from day one.",
            "tip": "Confirm immediate joining readiness for Chennai, Salem, Coimbatore, Hosur, or Trichy.",
        },
        {
            "question": "Are you comfortable with rotational/US healthcare shifts and learning internal SOPs?",
            "answer": "Confirm flexibility for operational/US healthcare hours or plant shifts, strong willingness to complete structured fresher training, and enthusiasm to pursue AAPC CPC, Pharmacovigilance, or GMP certifications while working.",
            "tip": "Keep it practical, positive, and focused on long-term reliability.",
        },
    ],
}


def analyze_job_fit(
    profile: ResumeProfile,
    title: str,
    company_name: str,
    jd_text: str,
    city: str = "Chennai",
) -> dict:
    """Analyze a job description or posting against the loaded resume and build a tailored kit."""
    combined = f"{title} {company_name} {jd_text}".lower()
    profile_blob = (profile.raw_text + " " + profile.headline + " " + " ".join(profile.skills)).lower()

    matched: list[str] = []
    missing_or_preferred: list[str] = []

    for label, patterns in JD_KEYWORDS.items():
        if any(_pattern_in_text(p, combined) for p in patterns):
            in_resume = any(_pattern_in_text(p, profile_blob) for p in patterns)
            if in_resume:
                matched.append(label)
            else:
                missing_or_preferred.append(label)

    for skill in profile.skills:
        patterns = SKILL_CATALOG.get(skill, [skill.lower()])
        if any(_pattern_in_text(p, combined) for p in patterns) and skill not in matched:
            matched.append(skill)

    exp_match = re.search(r"(\d+)\s*\+?\s*(?:years?|yrs?)", combined)
    req_years = int(exp_match.group(1)) if exp_match else 0
    requires_cert = any(_pattern_in_text(p, combined) for p in ("cpc", "ccs", "aapc", "ahima")) and "certified" in combined
    fresher_ok = any(p in combined for p in ("fresher", "trainee", "entry", "graduate", "0-1", "0 - 1", "0-2", "junior"))

    score = 52
    score += min(32, len(matched) * 7)
    if fresher_ok:
        score += 10
    if requires_cert and "AAPC CPC / AHIMA CCS" not in matched:
        score -= 10
    if req_years >= 2 and not fresher_ok:
        score -= 12

    fit_score = max(25, min(98, score))

    if fresher_ok and fit_score >= 70:
        verdict = "Strong Fresher Match — Apply Immediately"
    elif requires_cert or (req_years >= 2 and not fresher_ok):
        verdict = "Certification / Experience Listed — Apply as Trainee / Highlight Coding & B.Pharm Background"
    elif fit_score >= 65:
        verdict = "Good Match — Tailor Objective to Role Keywords"
    else:
        verdict = "Moderate Fit — Emphasize B.Pharm Pharmacology & Terminology"

    role_clean = title.strip() or "Medical Coding Trainee"
    comp_clean = company_name.strip() or "your organization"
    city_clean = city.strip() or "Tamil Nadu"
    domain_infer = "medical-coding"
    if any(k in combined for k in ("pharmacovigilance", "clinical research", "pharma", "qa", "qc", "gmp", "hplc")):
        domain_infer = "pharma-clinical"
    elif any(k in combined for k in ("hospital", "pharmacist", "diagnostic")):
        domain_infer = "hospitals-diagnostics"

    edu_line = profile.education[0] if profile.education else "Bachelor of Pharmacy (B.Pharm) graduate"
    matched_str = ", ".join(matched[:5]) or "pharmacology, ICD-10, CPT, HCPCS, anatomy, physiology, and medical terminology"
    tailored_objective = (
        f"{edu_line} seeking a {role_clean} role at {comp_clean} ({city_clean}) "
        f"to apply {matched_str} for accurate healthcare documentation, drug safety, and regulatory compliance."
    )

    tailored_bullets = [
        f"Pharmacy qualification ({edu_line}) with strong command of pharmacology, dosage forms, anatomy, and pathophysiology.",
        "Trained in ICD-10-CM, CPT, HCPCS reference guidelines, clinical documentation review, and coding/regulatory compliance.",
        "Completed B.Pharm academic research & laboratory documentation with strict attention to accuracy, SOPs, and scientific reporting.",
        f"Committed to healthcare data confidentiality, quality standards, and rapid upskilling for {comp_clean}'s {city_clean} team.",
    ]

    prep_tips = [
        f"Review top skills highlighted in this posting: {', '.join(matched[:4]) or 'Pharmacology, ICD-10, CPT, HCPCS, GMP/SOP basics'}.",
        "Prepare a clear 60-second summary of your B.Pharm coursework, final-year project, and coding/lab training.",
    ]
    if missing_or_preferred:
        prep_tips.append(f"Note gap/preferred items ({', '.join(missing_or_preferred[:3])}) and emphasize eagerness to clear certification or complete structured trainee onboarding.")
    else:
        prep_tips.append("Confirm immediate availability to join or relocate to the listed Tamil Nadu work location.")

    cover_kit = generate_cover_letter(profile, comp_clean, city_clean, role_clean, domain_infer)

    return {
        "fit_score": fit_score,
        "verdict": verdict,
        "domain": domain_infer,
        "matched_skills": matched,
        "missing_or_preferred": missing_or_preferred,
        "tailored_objective": tailored_objective,
        "tailored_bullets": tailored_bullets,
        "prep_tips": prep_tips,
        "cover_letter": cover_kit,
    }


def compute_followup_alerts(applications: list[dict], today: date | None = None) -> list[dict]:
    """Identify applications where follow-up is due (Applied >= 5 days ago or follow_up_date <= today)."""
    ref_today = today or date.today()
    alerts: list[dict] = []
    for app in applications:
        status = app.get("status", "")
        if status in ("Offer", "Archived"):
            continue
        due_reason = ""
        follow_str = (app.get("follow_up_date") or "").strip()
        applied_str = (app.get("applied_date") or "").strip()

        if follow_str:
            try:
                fdate = datetime.strptime(follow_str[:10], "%Y-%m-%d").date()
                if fdate <= ref_today:
                    due_reason = f"Scheduled follow-up ({follow_str})"
            except ValueError:
                pass

        if not due_reason and status == "Applied" and applied_str:
            try:
                adate = datetime.strptime(applied_str[:10], "%Y-%m-%d").date()
                days = (ref_today - adate).days
                if days >= 5:
                    due_reason = f"Applied {days} days ago — polite follow-up due"
            except ValueError:
                pass

        if due_reason:
            alerts.append(
                {
                    "id": app.get("id", ""),
                    "company_name": app.get("company_name", ""),
                    "city": app.get("city", ""),
                    "role": app.get("role", ""),
                    "status": status,
                    "due_reason": due_reason,
                    "followup_email": (
                        f"Subject: Follow-up on {app.get('role', 'B.Pharm / Medical Coding')} Application — {app.get('company_name', '')}\n\n"
                        f"Dear Hiring Team,\n\n"
                        f"I hope you are doing well. I am writing to kindly follow up on my application for the "
                        f"{app.get('role', 'Trainee')} position at {app.get('company_name', '')} ({app.get('city', 'Tamil Nadu')}) "
                        f"submitted on {applied_str or 'recently'}.\n\n"
                        f"As a B.Pharm graduate trained in pharmacology, clinical terminology, ICD-10, CPT, and HCPCS, "
                        f"I remain very enthusiastic about contributing to your team and am available immediately for an assessment or interview.\n\n"
                        f"Thank you for your time and consideration."
                    ),
                }
            )
    return alerts


def _bpharm_playbook_reply(profile: ResumeProfile, msg: str, focus_area: str) -> str | None:
    """Provide structured B.Pharm domain guidance when user asks pharmacy/industry career questions."""
    if focus_area == "pharmacovigilance" or any(
        k in msg for k in ("pharmacovigilance", "pv ", " pv", "icsr", "meddra", "argus", "drug safety")
    ):
        return (
            f"Pharmacovigilance (Drug Safety) Guide for {profile.name} (B.Pharm):\n\n"
            "Top Tamil Nadu Hiring Employers:\n"
            "- Accenture, IQVIA, ICON plc, Cognizant, TCS Life Sciences, Labcorp, Parexel (Chennai / Coimbatore)\n\n"
            "Core Interview Checklist to Master:\n"
            "1. 4 Mandatory ICSR Elements: Identifiable Patient, Identifiable Reporter, Suspect Drug, Adverse Reaction.\n"
            "2. Seriousness Criteria: Death, Life-threatening, Inpatient Hospitalization/Prolongation, Disability, Congenital Anomaly, Medically Important Event.\n"
            "3. MedDRA Hierarchy: SOC -> HLGT -> HLT -> PT -> LLT + Causality (Dechallenge / Rechallenge) & Narrative writing.\n"
            "4. E2B R3 XML standards & safety databases (Oracle Argus / ARISg).\n\n"
            "Pro Resume Tip: Highlight B.Pharm Pharmacology, Adverse Drug Reaction monitoring knowledge, and final-year research data accuracy."
        )

    if focus_area == "qa-qc-pharma" or any(
        k in msg for k in ("qa", "qc", "alcoa", "gmp", "cgmp", "hplc", "regulatory", "production", "formulation", "manufacturing")
    ):
        return (
            f"Pharma QA / QC / Regulatory Affairs Roadmap in Tamil Nadu ({profile.name}):\n\n"
            "Key TN Pharma Clusters & Companies:\n"
            "- Chennai / Gummidipoondi / Ennore / Alathur: Caplin Point, Piramal Pharma, Orchid Pharma, Solara Active, Fourrts, Apex Labs, Tablets India\n"
            "- Hosur / Salem / Ranipet: Micro Labs, Malladi Drugs, regional API & formulation units\n\n"
            "Top B.Pharm Interview Topics:\n"
            "- QA vs QC: QA oversees SOPs, BMR/BPR review, line clearance, Deviation & CAPA; QC performs HPLC, GC, dissolution, disintegration, assay, KF moisture, and stability testing.\n"
            "- ALCOA+ Data Integrity: Attributable, Legible, Contemporaneous, Original, Accurate + Complete, Consistent, Enduring, Available.\n"
            "- OOS (Out of Specification) vs OOT (Out of Trend) laboratory investigation workflow."
        )

    if focus_area == "hospital-clinical" or any(
        k in msg for k in ("hospital", "pharmacist", "mrb", "tnpsc", "dispens", "mrd", "clinical pharmacy")
    ):
        return (
            f"Hospital & Clinical Pharmacist Path across Tamil Nadu:\n\n"
            "Major TN Hospital Employers:\n"
            "- Apollo Hospitals (Chennai/Madurai/Trichy/Salem), Kauvery Hospital (Salem/Trichy/Hosur/Chennai), Manipal Hospitals (Salem/Chennai), KMCH & GKNM (Coimbatore), Aravind Eye Care.\n\n"
            "What Evaluators Look For:\n"
            "1. TN State Pharmacy Council Registration certificate + renewal validity.\n"
            "2. Prescription audit skills: dosage/renal checks, drug-drug interactions, LASA (Look-Alike Sound-Alike) safety, High-Alert medications, and cold-chain storage (2-8°C).\n"
            "3. Schedule H / H1 / X record keeping + Hospital MRD/Insurance billing coordination using your ICD-10 training.\n"
            "4. Govt Prep: Watch TN MRB Pharmacist & TNPSC Drug Inspector notifications."
        )

    if any(k in msg for k in ("compare", "pathway", "roadmap", "option", "b.pharm", "b pharm", "which job", "career")):
        return (
            f"B.Pharm Career Comparison in Tamil Nadu for {profile.name}:\n\n"
            "1. Medical Coding & RCM Trainee (Best near Salem/Coimbatore/Chennai): Uses anatomy, physiology & ICD-10/CPT. Rapid hiring for B.Pharm freshers at Vee Healthtek, Omega, Sagility, CorroHealth.\n"
            "2. Pharmacovigilance / Drug Safety Associate (Chennai IT/CRO hub): ICSR processing & MedDRA coding at Accenture, IQVIA, ICON, Cognizant, TCS.\n"
            "3. Pharma QA / QC / Regulatory Affairs (Chennai SIPCOT / Hosur / Ranipet): Lab testing, GMP documentation, formulation/API quality at Caplin Point, Orchid, Piramal, Solara, Micro Labs.\n"
            "4. Clinical Research / CDM Coordinator: Hospital trials (SRMC, CMC, KMCH) and CROs managing eCRF, GCP, and SAE tracking.\n"
            "5. Hospital Pharmacist & MRD Coding: Immediate local openings in Salem, Mettur, Erode & Coimbatore multi-specialty hospitals."
        )
    return None


def _extract_interview_count(msg: str) -> int:
    m = re.search(r"\b(\d{1,2})\b", msg)
    if not m:
        return 5
    return max(3, min(15, int(m.group(1))))


def _salary_experience_reply(
    profile: ResumeProfile,
    msg: str,
    city_hit: str,
    companies: list[dict],
) -> str | None:
    """Answer salary / package / experience queries realistically for TN B.Pharm roles."""
    is_salary_q = any(k in msg for k in ("salary", "ctc", "package", "pay", "50k", "40k", "30k", "lpa", "wage", "earning"))
    is_exp_q = any(k in msg for k in ("experience", "experienced", "1 yr", "1yr", "1 year", "2 year", "2 yr"))
    if not (is_salary_q or is_exp_q):
        return None

    target_city = city_hit.title() if city_hit else "Chennai"
    city_matches = [
        c for c in companies
        if any(target_city.lower() in city.lower() for city in c.get("cities", []))
    ]
    # Prefer MNCs / global pharma / specialty coding hubs that offer higher experienced pay bands
    high_band_ids = (
        "iqvia", "icon", "accenture", "optum", "corrohealth", "omega", "cognizant",
        "tcs", "parexel", "labcorp", "piramal", "caplin", "solara", "r1-rcm", "access",
    )
    prioritized = sorted(
        city_matches,
        key=lambda c: (
            1 if any(h in c.get("id", "") or h in c.get("name", "").lower() for h in high_band_ids) else 0,
            c.get("match_score", 0),
        ),
        reverse=True,
    )

    mention_50k = "50k" in msg or "50,000" in msg or "50000" in msg
    mention_1yr = any(k in msg for k in ("1 year", "1 yr", "1yr", "one year"))

    lines = [
        f"B.Pharm + Healthcare Salary & 1-Year Experienced Strategy ({target_city}):"
    ]
    if mention_50k or mention_1yr:
        lines.append(
            "\nReality Check for Rs. 50,000/month (~6 LPA) at 1 Year Experience in Chennai:\n"
            "- Standard 1-year medical coders/QC chemists usually earn Rs. 24,000–35,000/mo.\n"
            "- To reach Rs. 45,000–55,000/mo in Chennai, target specialty Tier-1 MNC tracks where experience + certification compound pay:"
        )
    else:
        lines.append("\nTypical Chennai B.Pharm Pay Bands (1 Year Experience):")

    lines.extend([
        "- Pharmacovigilance / Drug Safety MNCs (IQVIA, Accenture, ICON, Cognizant, TCS, Parexel, Labcorp): ~4.2–6.0 LPA with 1+ yr ICSR/MedDRA/Oracle Argus exposure.",
        "- Specialty Medical Coding (Optum, CorroHealth, Omega, R1 RCM, Episource): ~4.0–5.8 LPA when pairing 1 yr chart experience + **AAPC CPC** / **IP-DRG / HCC / Surgery** + US shift allowance/incentives.",
        "- Pharma Regulatory Affairs / Analytical QC (Piramal Pharma, Caplin Point, Orchid, Solara): ~3.5–5.2 LPA with CTD dossier or HPLC/Method Validation skill.",
    ])

    if prioritized:
        lines.append(f"\nTop Higher-Band Target Employers in {target_city}:")
        for c in prioritized[:6]:
            lines.append(f"- {c['name']} ({c.get('domain_label', '')}) — Roles: {', '.join(c.get('target_roles', [])[:2])}")

    lines.append(
        "\nFastest 3 Moves to Hit 50k/mo: (1) Clear AAPC CPC if in Coding (or highlight Argus/MedDRA if in PV), "
        "(2) Highlight audited quality/SLA metrics from your 1st year, and (3) Apply directly via global CRO/RCM portals listed in TN Company Directory -> Exact Jobs."
    )
    return "\n".join(lines)


def _offline_copilot_reply(
    profile: ResumeProfile,
    message: str,
    companies: list[dict],
    open_jobs: list[dict],
    applications: list[dict],
    focus_area: str = "all",
) -> str:
    msg = message.lower().strip()
    clean_words = re.findall(r"[a-z0-9]+", msg)

    # Natural greeting handler instead of dumping random jobs
    if len(clean_words) <= 3 and any(w in ("hi", "hello", "hey", "hai", "hii", "namaste", "morning", "evening") for w in clean_words):
        return (
            f"Hi {profile.name}! Ready to help with your **B.Pharm & Tamil Nadu Healthcare** job search.\n\n"
            "Try asking things like:\n"
            "- **Chennai 1-year experienced B.Pharm / 50k salary companies**\n"
            "- **Give me 10 B.Pharm & Medical Coding interview questions**\n"
            "- **Pharmacovigilance ICSR & MedDRA fresher companies in Chennai**\n"
            "- **Draft an HR message for Vee Healthtek in Salem**"
        )

    city_hit = next(
        (c for c in ("chennai", "salem", "mettur", "coimbatore", "trichy", "madurai", "vellore", "hosur", "erode", "tirunelveli", "gummidipoondi") if c in msg),
        "",
    )

    if any(k in msg for k in ("follow", "pending", "status", "applied", "tracker")):
        alerts = compute_followup_alerts(applications)
        to_apply = [a for a in applications if a.get("status") == "To Apply"]
        lines = [f"Application Summary ({len(applications)} tracked):"]
        if alerts:
            lines.append("\nFollow-ups Due:")
            for al in alerts[:5]:
                lines.append(f"- {al['company_name']} ({al['city']}): {al['due_reason']}")
        else:
            lines.append("\nNo overdue follow-ups right now.")
        if to_apply:
            lines.append(f"\nReady to Apply ({len(to_apply)} saved): " + ", ".join(a["company_name"] for a in to_apply[:5]))
        lines.append("\nTip: Open Interview & Follow-Ups tab to copy ready follow-up emails.")
        return "\n".join(lines)

    if any(k in msg for k in ("interview", "question", "quiz", "mock", "prepare")):
        count = _extract_interview_count(msg)
        topic = "medical-coding"
        if focus_area == "qa-qc-pharma" or any(k in msg for k in ("qa", "qc", "gmp", "alcoa", "hplc", "regulatory")):
            topic = "qa-qc-pharma"
        elif focus_area in ("pharmacovigilance", "clinical-research") or any(k in msg for k in ("pharma", "pv", "pharmacovigilance", "clinical", "cro", "icsr", "meddra")):
            topic = "pharma-clinical"
        elif focus_area == "hospital-clinical" or any(k in msg for k in ("hospital", "pharmacist", "dispens", "mrd")):
            topic = "hospitals-diagnostics"
        elif "hr" in msg or "introduce" in msg or "yourself" in msg:
            topic = "hr-fresher"

        # Assemble `count` unique questions starting from primary track and topping up from adjacent B.Pharm banks
        ordered_topics = [topic] + [t for t in ("medical-coding", "pharma-clinical", "qa-qc-pharma", "hospitals-diagnostics", "hr-fresher") if t != topic]
        collected_qs: list[tuple[str, dict]] = []
        seen_q: set[str] = set()
        for t_key in ordered_topics:
            for item in INTERVIEW_BANK.get(t_key, []):
                if item["question"] not in seen_q:
                    seen_q.add(item["question"])
                    collected_qs.append((t_key, item))
                if len(collected_qs) >= count:
                    break
            if len(collected_qs) >= count:
                break

        out = [f"Top {len(collected_qs)} B.Pharm & Healthcare Interview Questions ({topic.replace('-', ' ').title()} + Core Tracks):"]
        for i, (t_key, q) in enumerate(collected_qs, start=1):
            tag = "" if t_key == topic else f" [{t_key.replace('-', ' ').title()}]"
            out.append(f"\n{i}. **Q{tag}:** {q['question']}\n   Answer: {q['answer']}\n   Tip: {q['tip']}")
        return "\n".join(out)

    salary_reply = _salary_experience_reply(profile, msg, city_hit, companies)
    if salary_reply:
        return salary_reply

    if any(k in msg for k in ("cover", "email", "message", "draft")):
        target_comp = companies[0]["name"] if companies else "Vee Healthtek"
        target_city = city_hit.title() if city_hit else (profile.preferred_city or "Chennai")
        role_guess = "Medical Coding Trainee"
        domain_guess = "medical-coding"
        if focus_area == "pharmacovigilance" or "pv" in msg or "pharmacovigilance" in msg:
            role_guess = "Pharmacovigilance / Drug Safety Associate (Trainee)"
            domain_guess = "pharma-clinical"
        elif focus_area == "qa-qc-pharma" or "qa" in msg or "qc" in msg:
            role_guess = "QA / QC Chemist Trainee (B.Pharm)"
            domain_guess = "pharma-clinical"
        elif focus_area == "hospital-clinical" or "pharmacist" in msg:
            role_guess = "Hospital Pharmacist (B.Pharm)"
            domain_guess = "hospitals-diagnostics"
        kit = generate_cover_letter(profile, target_comp, target_city, role_guess, domain_guess)
        return f"Draft Subject: {kit['subject']}\n\nShort HR Message:\n{kit['short_message']}\n\nFull Email:\n{kit['email_body']}"

    bpharm_answer = _bpharm_playbook_reply(profile, msg, focus_area)
    if bpharm_answer:
        return bpharm_answer

    from app.jobs_fetcher import is_bpharm_healthcare_relevant

    relevant_jobs = [j for j in open_jobs if is_bpharm_healthcare_relevant(j.get("title", ""))]
    filtered_jobs = relevant_jobs
    if city_hit:
        filtered_jobs = [j for j in relevant_jobs if city_hit in f"{j.get('city', '')} {j.get('location', '')}".lower()]
        # Rank exact primary city matches & higher fit scores first
        filtered_jobs.sort(
            key=lambda j: (
                1 if (j.get("city") or "").lower() == city_hit else 0,
                j.get("match_score", 0),
            ),
            reverse=True,
        )

    filtered_comps = companies
    if city_hit:
        target = "salem" if city_hit == "mettur" else city_hit
        filtered_comps = [c for c in companies if any(target in x.lower() for x in c.get("cities", []))]

    lines = [
        f"B.Pharm & Healthcare Recommendations for {profile.name} ({profile.headline})"
        + (f" in {city_hit.title()}" if city_hit else " across Tamil Nadu")
        + ":"
    ]
    if filtered_jobs:
        lines.append("\nRelevant Open Postings Found:")
        for j in filtered_jobs[:5]:
            lines.append(f"- {j['title']} @ {j['company_name']} ({j['city']}) — {j['match_score']}% fit [{j.get('fresher_fit', '')}]")
    if filtered_comps:
        lines.append("\nTop Matching Tamil Nadu Employers:")
        for c in filtered_comps[:5]:
            lines.append(f"- {c['name']} ({', '.join(c.get('cities', []))}) — {c.get('match_score', 80)}% fit | Roles: {', '.join(c.get('target_roles', [])[:2])}")
    if not filtered_jobs and not filtered_comps:
        lines.append("Try clicking 'Refresh Live Jobs' on Exact Job Postings or switch city to Salem, Chennai, or Coimbatore.")
    return "\n".join(lines)


def _extract_interaction_text(data: dict) -> str:
    """Extract text reply from Gemini Interactions API response steps (or outputs fallback)."""
    text_parts: list[str] = []
    for step in data.get("steps", []):
        if step.get("type") == "model_output":
            for block in step.get("content", []):
                if block.get("type") == "text" and block.get("text"):
                    text_parts.append(block["text"])
    if not text_parts:
        for block in data.get("outputs", []):
            if block.get("type") == "text" and block.get("text"):
                text_parts.append(block["text"])
    return "\n".join(text_parts).strip()


def ask_copilot(
    profile: ResumeProfile,
    message: str,
    companies: list[dict],
    open_jobs: list[dict],
    applications: list[dict],
    api_key: str = "",
    focus_area: str = "all",
    history: list[dict] | None = None,
) -> dict[str, str]:
    """Answer B.Pharm and TN healthcare career queries via Gemini Interactions API or built-in coach."""
    raw_key = api_key or os.environ.get("GEMINI_API_KEY", "")
    key = "".join(raw_key.strip().strip('"').strip("'").split())
    last_error = ""
    if key:
        comp_brief = "; ".join(
            f"{c['name']} [{c.get('domain', '')}] ({', '.join(c.get('cities', [])[:2])}, {c.get('match_score', 0)}%)"
            for c in companies[:14]
        )
        jobs_brief = "; ".join(
            f"{j['title']} at {j['company_name']} ({j['city']}, {j.get('match_score', 0)}%)"
            for j in open_jobs[:10]
        )
        apps_brief = "; ".join(f"{a['company_name']} [{a['status']}]" for a in applications[:10]) or "None yet"
        track_desc = BPHARM_TRACKS.get(focus_area, BPHARM_TRACKS["all"])

        history_lines: list[str] = []
        for turn in (history or [])[-6:]:
            role_label = "User" if turn.get("role") == "user" else "Coach"
            content = str(turn.get("text") or "").strip()[:500]
            if content:
                history_lines.append(f"{role_label}: {content}")
        history_block = "\n".join(history_lines)

        system_instruction = (
            "You are a specialized B.Pharm & Tamil Nadu Healthcare Career AI Copilot.\n"
            "Expertise areas:\n"
            "1. Medical Coding & RCM (ICD-10-CM, CPT, HCPCS, J-codes, Anatomy/Pharmacology linkage, provider queries).\n"
            "2. Pharmacovigilance & Drug Safety (4 valid ICSR criteria, MedDRA hierarchy SOC/PT/LLT, Oracle Argus, Seriousness, Dechallenge/Rechallenge, E2B R3).\n"
            "3. Pharma Manufacturing QA / QC / Regulatory Affairs (GMP/Schedule M, ALCOA+, OOS vs OOT, Deviation vs CAPA, HPLC/Dissolution, ICH Stability, CTD dossiers).\n"
            "4. Clinical Research & CDM (ICH-GCP, eCRF, Informed Consent, SAE reporting).\n"
            "5. Hospital & Clinical Pharmacy in Tamil Nadu (Prescription verification, LASA drugs, cold-chain insulin storage, Schedule H/H1/X, TN Pharmacy Council, MRB Pharmacist/Drug Inspector exams).\n\n"
            "Strict grounding rules:\n"
            "- Never fabricate job openings, certifications (e.g., do not claim AAPC CPC if not in the resume), or work experience.\n"
            "- Keep advice practical, structured with concise bullet points, and directly relevant to Tamil Nadu employers and B.Pharm freshers/graduates."
        )

        prompt_parts = [
            f"Active B.Pharm Track Focus: {track_desc}",
            f"Candidate Profile: {profile.name} | {profile.headline} | Base City: {profile.preferred_city} | "
            f"Skills: {', '.join(profile.skills)} | Education: {'; '.join(profile.education)}",
            f"Top Matched TN Companies: {comp_brief}",
            f"Loaded Exact Job Postings: {jobs_brief or 'None cached yet'}",
            f"Tracked Applications: {apps_brief}",
        ]
        if history_block:
            prompt_parts.append(f"Recent Conversation:\n{history_block}")
        prompt_parts.append(f"User Question: {message}")
        prompt = "\n\n".join(prompt_parts)

        preferred = os.environ.get("GEMINI_MODEL", "").strip()
        model_candidates = (preferred, *DEFAULT_GEMINI_MODELS) if preferred else DEFAULT_GEMINI_MODELS

        headers = {
            "x-goog-api-key": key,
            "Content-Type": "application/json",
            "Api-Revision": API_REVISION,
        }

        error_notes: list[str] = []
        try:
            with httpx.Client(timeout=15.0) as client:
                for model_name in dict.fromkeys(m for m in model_candidates if m):
                    try:
                        resp = client.post(
                            INTERACTIONS_URL,
                            headers=headers,
                            json={
                                "model": model_name,
                                "system_instruction": system_instruction,
                                "input": prompt,
                                "store": False,
                            },
                        )
                        if resp.status_code == 200:
                            reply_text = _extract_interaction_text(resp.json())
                            if reply_text:
                                return {"reply": reply_text, "mode": f"gemini:{model_name}"}
                            error_notes.append(f"{model_name}: empty response")
                        else:
                            err_detail = ""
                            try:
                                parsed = resp.json()
                                if isinstance(parsed, list) and parsed:
                                    parsed = parsed[0]
                                err_obj = (parsed.get("error") or {}) if isinstance(parsed, dict) else {}
                                err_msg = str(err_obj.get("message") or "").strip()
                                err_code = str(err_obj.get("code") or "").strip()
                                err_detail = err_msg or err_code
                            except Exception:
                                pass
                            error_notes.append(
                                f"{model_name}: HTTP {resp.status_code}" + (f" ({err_detail[:120]})" if err_detail else "")
                            )
                            # If key itself failed or location blocked, test generateContent fallback once below
                            if resp.status_code in (400, 401, 403):
                                break
                    except Exception as inner_exc:
                        error_notes.append(f"{model_name}: {type(inner_exc).__name__}")

                # Fallback check against standard generateContent endpoint cleanly
                gc_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
                try:
                    gc_resp = client.post(
                        gc_url,
                        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                        json={
                            "systemInstruction": {"parts": [{"text": system_instruction}]},
                            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        },
                    )
                    if gc_resp.status_code == 200:
                        cands = gc_resp.json().get("candidates") or []
                        parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                        gc_text = "\n".join(str(p.get("text") or "") for p in parts if p.get("text")).strip()
                        if gc_text:
                            return {"reply": gc_text, "mode": "gemini:gemini-3.5-flash-lite"}
                    else:
                        gc_err = ""
                        try:
                            g_obj = (gc_resp.json().get("error") or {}) if isinstance(gc_resp.json(), dict) else {}
                            gc_err = str(g_obj.get("message") or g_obj.get("status") or "")[:120]
                        except Exception:
                            pass
                        error_notes.append(f"generateContent: HTTP {gc_resp.status_code}" + (f" ({gc_err})" if gc_err else ""))
                except Exception as gc_exc:
                    error_notes.append(f"generateContent: {type(gc_exc).__name__}")
        except Exception as outer_exc:
            error_notes.append(type(outer_exc).__name__)
        last_error = " | ".join(error_notes[:2])

    res: dict[str, str] = {
        "reply": _offline_copilot_reply(
            profile,
            message,
            companies,
            open_jobs,
            applications,
            focus_area=focus_area,
        ),
        "mode": "built-in-assistant",
    }
    if last_error:
        res["fallback_reason"] = last_error
    return res

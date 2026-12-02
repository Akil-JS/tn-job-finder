"""Exact job posting fetcher across Workday, Oracle Cloud, SmartRecruiters, and live web."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import httpx
from lxml import html as lxml_html

from app.resume_parser import ResumeProfile, SKILL_CATALOG
from app.tn_companies import CURATED_COMPANIES, TN_HUBS

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

TN_LOCATION_MARKERS = [
    "chennai", "coimbatore", "salem", "madurai", "trichy", "tiruchirappalli",
    "hosur", "erode", "vellore", "tirunelveli", "ranipet", "gummidipoondi",
    "chengalpattu", "kanchipuram", "namakkal", "mettur", "thanjavur",
    "tiruppur", "tamil nadu", "tamilnadu",
]

DEFAULT_SNAPSHOT_PATH = Path(__file__).resolve().parent / "open_jobs_snapshot.json"

IRRELEVANT_TITLE_PATTERNS = (
    "hr advisor",
    "hr consultant",
    "hr transformation",
    "hr recruiter",
    "human resources",
    "talent acquisition",
    "recruiter",
    "principal engineer",
    "software engineer",
    "robotics educator",
    "coding and robotics",
    "business development",
    "tele callers",
    "telecaller",
    "customer support",
    "devops",
    "full stack",
    "payroll",
    "chartered accountant",
    "tax manager",
    "facilities manager",
    "sales, marketing",
)

HEALTHCARE_POSITIVE_PATTERNS = (
    "medical",
    "coding",
    "coder",
    "icd",
    "cpt",
    "hcpcs",
    "rcm",
    "billing",
    "payment posting",
    "credentialing",
    "ar caller",
    "ar analyst",
    "ar calling",
    "accounts receivable",
    "claims",
    "pharma",
    "pharmacist",
    "pharmacovigilance",
    "drug safety",
    "icsr",
    "meddra",
    "clinical",
    "trial",
    "regulatory",
    "qa",
    "qc",
    "gmp",
    "tmf",
    "cra",
    "crc",
    "cdc",
    "safety",
    "health",
    "hospital",
    "laboratory",
    "scientific",
)


def is_bpharm_healthcare_relevant(title: str) -> bool:
    """Filter out unrelated corporate HR/Software/Accounting/Teaching jobs from feeds."""
    low = f" {(title or '').lower()} "
    if any(bad in low for bad in IRRELEVANT_TITLE_PATTERNS):
        return False
    if any(k in low for k in HEALTHCARE_POSITIVE_PATTERNS):
        return True
    return True


def _job_id(source: str, url_or_key: str) -> str:
    return f"job-{source}-{hashlib.sha1(url_or_key.encode('utf-8', errors='ignore')).hexdigest()[:10]}"


def _extract_tn_city(location_text: str, fallback: str = "Tamil Nadu") -> str:
    low = (location_text or "").lower()
    if "tiruchirappalli" in low:
        return "Trichy"
    for hub in TN_HUBS:
        if hub["city"].lower() in low:
            return hub["city"]
    return fallback


def _is_tamil_nadu_or_india(location_text: str) -> bool:
    low = (location_text or "").lower()
    if any(m in low for m in TN_LOCATION_MARKERS):
        return True
    if "remote" in low and "india" in low:
        return True
    return False


def score_job_posting(profile: ResumeProfile, job: dict, selected_city: str = "") -> dict:
    """Score an individual job posting against the candidate resume and compute eligibility."""
    title = job.get("title", "")
    loc = job.get("location", "")
    desc = job.get("summary", "")
    company = job.get("company_name", "")
    domain = job.get("domain", "medical-coding")
    blob = f"{title} {desc} {company} {loc}".lower()

    matched: list[str] = []
    for skill in profile.skills:
        patterns = SKILL_CATALOG.get(skill, [skill.lower()])
        if any(p.strip() in blob for p in patterns) or skill.lower() in blob:
            matched.append(skill)

    # Highlight resume strengths relevant even if title is concise
    has_coding = "ICD-10" in profile.skills or "Medical Coding" in profile.skills
    has_pharma = "Pharmacy (B.Pharm)" in profile.skills

    score = 35
    if any(
        k in blob
        for k in (
            "medical cod",
            "icd",
            "cpt",
            "hcpcs",
            "rcm",
            "medical billing",
            "claims",
            "payment posting",
            "ar caller",
            "ar calling",
            "ar analyst",
            "credentialing",
        )
    ):
        score += 32 if has_coding else 15
    elif any(k in blob for k in ("pharmacovigilance", "drug safety", "icsr", "clinical", "pharma", "pharmacist", "qa", "qc")):
        score += 28 if has_pharma else 14
    elif any(k in blob for k in ("healthcare", "hospital", "medical", "records")):
        score += 20

    score += min(24, len(matched) * 6)

    # Experience / certification eligibility assessment
    exp_years_match = re.search(r"(\d+)\s*\+?\s*(?:years?|yrs?)", blob)
    req_years = int(exp_years_match.group(1)) if exp_years_match else 0
    requires_cert = any(k in blob for k in ("cpc certified", "certified medical coder", "ccs certified", "aapc cpc", "ahima"))
    fresher_explicit = any(k in blob for k in ("fresher", "trainee", "entry", "graduate", "junior", "associate", "0-1", "0 - 1", "0-2"))

    missing_or_preferred: list[str] = []
    if requires_cert:
        missing_or_preferred.append("AAPC CPC / AHIMA certification noted")
        score -= 8
    if req_years >= 2 and not fresher_explicit:
        missing_or_preferred.append(f"{req_years}+ years experience listed")
        score -= 10

    if selected_city and selected_city.lower() in loc.lower():
        score += 6
    elif any(c in loc.lower() for c in ("chennai", "salem", "coimbatore", "trichy", "madurai")):
        score += 4

    if fresher_explicit:
        fresher_fit = "Fresher Eligible"
        score += 6
    elif requires_cert or req_years >= 2:
        fresher_fit = "Experience / Cert Preferred"
    else:
        fresher_fit = "Check Fresher Fit"

    job_copy = dict(job)
    job_copy["match_score"] = max(20, min(99, score))
    job_copy["matched_skills"] = matched[:6]
    job_copy["missing_skills"] = missing_or_preferred
    job_copy["fresher_fit"] = fresher_fit
    job_copy["is_walkin"] = "walk-in" in blob or "walk in" in blob
    return job_copy


def _fetch_workday_company(company: dict, query: str = "", city: str = "", limit: int = 12, client: httpx.Client | None = None) -> list[dict]:
    cfg = company.get("ats_config") or {}
    base = cfg.get("base", "").rstrip("/")
    tenant = cfg.get("tenant", "")
    site = cfg.get("site", "")
    if not (base and tenant and site):
        return []

    url = f"{base}/wday/cxs/{tenant}/{site}/jobs"
    role_hint = query.strip()
    if not role_hint:
        if company.get("domain") == "medical-coding":
            role_hint = "Medical Coding"
        elif company.get("domain") == "pharma-clinical":
            role_hint = "Clinical"
    search_text = " ".join(part for part in (city.strip() or "Chennai", role_hint) if part).strip()
    headers = {
        "User-Agent": BROWSER_UA,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": base,
        "Referer": f"{base}/{site}",
    }
    own = client is None
    if own:
        client = httpx.Client(timeout=10.0, follow_redirects=True)
    jobs: list[dict] = []
    try:
        resp = client.post(url, json={"appliedFacets": {}, "limit": limit, "offset": 0, "searchText": search_text}, headers=headers)
        if resp.status_code != 200:
            return []
        postings = resp.json().get("jobPostings", [])
        for p in postings:
            title = (p.get("title") or "").strip()
            ext_path = (p.get("externalPath") or "").strip()
            loc = (p.get("locationsText") or "").strip() or (city or "Chennai, India")
            if not title or not ext_path or not is_bpharm_healthcare_relevant(title):
                continue
            apply_url = f"{base}/{site}{ext_path}"
            jobs.append(
                {
                    "id": _job_id("wd", apply_url),
                    "company_id": company["id"],
                    "company_name": company["name"],
                    "domain": company["domain"],
                    "title": title,
                    "city": _extract_tn_city(f"{loc} {ext_path}", fallback=city or (company["cities"][0] if company["cities"] else "Chennai")),
                    "location": loc,
                    "posted_date": (p.get("postedOn") or "Recent").strip(),
                    "apply_url": apply_url,
                    "source_ats": "Workday ATS",
                    "summary": f"{company['name']} direct Workday posting ({loc}).",
                }
            )
    except Exception:
        return []
    finally:
        if own:
            client.close()
    return jobs


def _fetch_oracle_company(company: dict, query: str = "", city: str = "", limit: int = 20, client: httpx.Client | None = None) -> list[dict]:
    cfg = company.get("ats_config") or {}
    host = cfg.get("host", "").rstrip("/")
    site_num = cfg.get("site_number", "")
    portal_base = cfg.get("portal_base", "").rstrip("/")
    if not (host and site_num):
        return []

    keyword = query.strip() or ("Coding" if company["domain"] == "medical-coding" else "")
    finder = f"findReqs;siteNumber={site_num},limit={limit},offset=0"
    if keyword:
        finder += f",keyword={quote_plus(keyword)}"
    url = f"{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder={finder}"

    own = client is None
    if own:
        client = httpx.Client(timeout=10.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
    jobs: list[dict] = []
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return []
        reqs = resp.json().get("items", [{}])[0].get("requisitionList", [])
        for r in reqs:
            req_id = str(r.get("Id") or "").strip()
            title = (r.get("Title") or "").strip()
            primary_loc = (r.get("PrimaryLocation") or "").strip()
            if not req_id or not title or not is_bpharm_healthcare_relevant(title):
                continue
            if not _is_tamil_nadu_or_india(primary_loc) and "india" not in primary_loc.lower():
                continue
            if city and city.lower() not in primary_loc.lower() and not any(m in primary_loc.lower() for m in TN_LOCATION_MARKERS):
                continue
            apply_url = f"{portal_base}/{req_id}"
            jobs.append(
                {
                    "id": _job_id("orc", apply_url),
                    "company_id": company["id"],
                    "company_name": company["name"],
                    "domain": company["domain"],
                    "title": title,
                    "city": _extract_tn_city(primary_loc, fallback=city or "Chennai"),
                    "location": primary_loc or "Tamil Nadu, India",
                    "posted_date": (r.get("PostedDate") or "Recent")[:10],
                    "apply_url": apply_url,
                    "source_ats": "Oracle Cloud ATS",
                    "summary": (r.get("ShortDescriptionStr") or f"{company['name']} Oracle Cloud requisition ({primary_loc}).").strip(),
                }
            )
    except Exception:
        return []
    finally:
        if own:
            client.close()
    return jobs


def _fetch_smartrecruiters_company(company: dict, city: str = "", limit: int = 15, client: httpx.Client | None = None) -> list[dict]:
    cfg = company.get("ats_config") or {}
    cid = cfg.get("company_id", "")
    if not cid:
        return []
    url = f"https://api.smartrecruiters.com/v1/companies/{cid}/postings"
    own = client is None
    if own:
        client = httpx.Client(timeout=10.0, headers={"User-Agent": BROWSER_UA})
    jobs: list[dict] = []
    try:
        resp = client.get(url, params={"limit": limit, "country": "in"})
        if resp.status_code != 200:
            return []
        for p in resp.json().get("content", []):
            title = (p.get("name") or "").strip()
            pid = p.get("id") or ""
            loc_obj = p.get("location") or {}
            loc_str = ", ".join(x for x in (loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")) if x)
            if not title or not pid or not is_bpharm_healthcare_relevant(title):
                continue
            if city and city.lower() not in loc_str.lower() and "tamil nadu" not in loc_str.lower():
                continue
            apply_url = f"https://jobs.smartrecruiters.com/{cid}/{pid}"
            jobs.append(
                {
                    "id": _job_id("sr", apply_url),
                    "company_id": company["id"],
                    "company_name": company["name"],
                    "domain": company["domain"],
                    "title": title,
                    "city": _extract_tn_city(loc_str, fallback=city or "Chennai"),
                    "location": loc_str or "India",
                    "posted_date": (p.get("releasedDate") or "Recent")[:10],
                    "apply_url": apply_url,
                    "source_ats": "SmartRecruiters ATS",
                    "summary": f"{company['name']} direct SmartRecruiters posting ({loc_str}).",
                }
            )
    except Exception:
        return []
    finally:
        if own:
            client.close()
    return jobs


def _fetch_vee_openings(company: dict, client: httpx.Client | None = None) -> list[dict]:
    url = (company.get("ats_config") or {}).get("openings_url") or "https://careers.veehealthtek.com/current-openings"
    own = client is None
    if own:
        client = httpx.Client(timeout=10.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
    jobs: list[dict] = []
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return []
        doc = lxml_html.fromstring(resp.text)
        seen: set[str] = set()
        for a in doc.xpath("//a[@href]"):
            href = (a.get("href") or "").strip()
            txt = re.sub(r"\s+", " ", a.text_content() or "").strip()
            if (
                "current-openings/" in href
                and href not in seen
                and txt
                and "read more" not in txt.lower()
                and is_bpharm_healthcare_relevant(txt)
            ):
                seen.add(href)
                jobs.append(
                    {
                        "id": _job_id("vee", href),
                        "company_id": company["id"],
                        "company_name": company["name"],
                        "domain": company["domain"],
                        "title": txt,
                        "city": "Salem",
                        "location": "Salem / Chennai / Trichy, Tamil Nadu",
                        "posted_date": "Active",
                        "apply_url": href,
                        "source_ats": "Vee Healthtek Careers",
                        "summary": "Direct current-openings category page on Vee Healthtek Careers.",
                    }
                )
    except Exception:
        return []
    finally:
        if own:
            client.close()
    return jobs


def _fetch_ecare_openings(company: dict, client: httpx.Client | None = None) -> list[dict]:
    """Fetch live Chennai RCM/Billing/Coding openings from e-Care India careers."""
    url = company.get("careers_url") or "https://www.ecareindia.com/careers/"
    own = client is None
    if own:
        client = httpx.Client(timeout=12.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
    jobs: list[dict] = []
    seen_urls: set[str] = set()
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return []
        doc = lxml_html.fromstring(resp.text)
        for anchor in doc.xpath("//a[contains(@href, 'awsm_job_openings')]"):
            href = (anchor.get("href") or "").strip()
            raw_title = re.sub(r"\s+", " ", anchor.text_content() or "").strip()
            if not href or href in seen_urls or not raw_title:
                continue
            title = re.split(
                r"\s+(?:Billing Operations|AR Calling|Credentialing|Support)\s+Chennai\b",
                raw_title,
                maxsplit=1,
            )[0].strip()
            title = re.sub(r"\s*More Details\s*$", "", title, flags=re.IGNORECASE).strip()
            if not title or not is_bpharm_healthcare_relevant(title):
                continue
            seen_urls.add(href)
            jobs.append(
                {
                    "id": _job_id("ecare", href),
                    "company_id": company.get("id", "ecare-india"),
                    "company_name": company.get("name", "e-Care India Pvt Ltd"),
                    "domain": "medical-coding",
                    "title": title,
                    "city": "Chennai",
                    "location": "Chennai, Tamil Nadu",
                    "posted_date": "Active",
                    "apply_url": href,
                    "source_ats": "e-Care India Careers",
                    "summary": f"{company.get('name', 'e-Care India')} direct Chennai healthcare RCM / billing requisition.",
                }
            )
    except Exception:
        return []
    finally:
        if own:
            client.close()
    return jobs


def _fetch_internshala_openings(city: str = "", client: httpx.Client | None = None) -> list[dict]:
    """Fetch Tamil Nadu and remote Medical Coding / B.Pharm jobs from Internshala public listings."""
    pages = [
        ("https://internshala.com/jobs/medical-coding-jobs/", "medical-coding"),
        ("https://internshala.com/jobs/medical-coding-jobs-in-chennai/", "medical-coding"),
        ("https://internshala.com/jobs/pharmaceutical-jobs/", "pharma-clinical"),
    ]
    city_filter = city.strip().lower()
    own = client is None
    if own:
        client = httpx.Client(timeout=12.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
    jobs: list[dict] = []
    seen_urls: set[str] = set()
    try:
        for page_url, default_domain in pages:
            try:
                resp = client.get(page_url)
                if resp.status_code != 200:
                    continue
                doc = lxml_html.fromstring(resp.text)
                for card in doc.xpath("//div[contains(@class,'individual_internship')]"):
                    title = re.sub(
                        r"\s+",
                        " ",
                        " ".join(card.xpath(".//a[contains(@class,'job-title-href')]//text()")),
                    ).strip()
                    comp = re.sub(
                        r"\s+",
                        " ",
                        " ".join(card.xpath(".//p[contains(@class,'company-name')]//text()")),
                    ).strip()
                    loc_text = re.sub(
                        r"\s+",
                        " ",
                        " ".join(card.xpath(".//div[contains(@class,'locations')]//text()")),
                    ).strip()
                    rel_href = (card.xpath(".//a[contains(@class,'job-title-href')]/@href") or [""])[0].strip()
                    if not title or not rel_href or not is_bpharm_healthcare_relevant(title):
                        continue
                    t_low = title.lower()
                    if not any(
                        kw in t_low
                        for kw in (
                            "medical",
                            "ar caller",
                            "rcm",
                            "billing",
                            "pharmac",
                            "clinical",
                            "drug safety",
                            "icd",
                        )
                    ):
                        continue

                    full_url = f"https://internshala.com{rel_href}" if rel_href.startswith("/") else rel_href
                    if full_url in seen_urls:
                        continue

                    slug_and_loc = f"{rel_href} {loc_text}".lower()
                    matched_city = _extract_tn_city(slug_and_loc, fallback="")
                    is_remote = any(tok in slug_and_loc for tok in ("remote", "work-from-home", "work from home"))
                    if not matched_city and not is_remote:
                        continue
                    if city_filter and matched_city and city_filter not in matched_city.lower() and not is_remote:
                        continue

                    loc_display = (
                        f"{matched_city}, Tamil Nadu"
                        if matched_city
                        else "Remote / Work From Home (India)"
                    )
                    domain = default_domain
                    if any(k in t_low for k in ("medical coding", "ar caller", "rcm", "billing")):
                        domain = "medical-coding"
                    elif "pharmacist" in t_low or "medical counsellor" in t_low:
                        domain = "hospitals-diagnostics"

                    seen_urls.add(full_url)
                    jobs.append(
                        {
                            "id": _job_id("insh", full_url),
                            "company_id": "",
                            "company_name": comp or "Healthcare Employer",
                            "domain": domain,
                            "title": title,
                            "city": matched_city or "Remote",
                            "location": loc_display,
                            "posted_date": "Active",
                            "apply_url": full_url,
                            "source_ats": "Internshala Jobs",
                            "summary": f"{title} at {comp or 'Employer'} ({loc_display}).",
                        }
                    )
            except Exception:
                continue
    finally:
        if own:
            client.close()
    return jobs


def _search_ddg_exact_postings(company_name: str, city: str = "", query: str = "", limit: int = 8, client: httpx.Client | None = None) -> list[dict]:
    """Search DuckDuckGo Lite specifically for exact job posting URLs (ATS + Job boards)."""
    city_part = city.strip() or "Tamil Nadu"
    role_part = query.strip() or "Medical Coding OR Pharmacist"
    q = f'"{company_name}" ({role_part}) "{city_part}" (site:myworkdayjobs.com OR site:oraclecloud.com OR site:naukri.com OR site:in.indeed.com OR site:linkedin.com/jobs)'

    own = client is None
    if own:
        client = httpx.Client(timeout=10.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True)
    jobs: list[dict] = []
    try:
        resp = client.post("https://lite.duckduckgo.com/lite/", data={"q": q})
        if resp.status_code != 200 or not resp.text:
            return []
        doc = lxml_html.fromstring(resp.text)
        links = doc.xpath('//a[contains(@class, "result-link")]')
        snippets = doc.xpath('//*[contains(@class, "result-snippet")]')
        for idx, anchor in enumerate(links[:limit]):
            href = (anchor.get("href") or "").strip()
            title = re.sub(r"\s+", " ", anchor.text_content() or "").strip()
            snippet = re.sub(r"\s+", " ", snippets[idx].text_content() or "").strip() if idx < len(snippets) else ""
            if not href.startswith("http") or not title:
                continue
            host = urlparse(href).netloc.replace("www.", "")
            jobs.append(
                {
                    "id": _job_id("ddg", href),
                    "company_id": "",
                    "company_name": company_name,
                    "domain": "medical-coding",
                    "title": title,
                    "city": _extract_tn_city(f"{title} {snippet} {href}", fallback=city_part),
                    "location": f"{city_part}, Tamil Nadu ({host})",
                    "posted_date": "Live Search",
                    "apply_url": href,
                    "source_ats": host,
                    "summary": snippet or f"Live job search match on {host}.",
                }
            )
    except Exception:
        return []
    finally:
        if own:
            client.close()
    return jobs


def fetch_company_exact_jobs(
    company: dict,
    city: str = "",
    query: str = "",
    profile: ResumeProfile | None = None,
) -> dict:
    """Fetch exact live job postings for a single company (ATS first, then live job search)."""
    ats_type = company.get("ats_type", "portal")
    jobs: list[dict] = []

    with httpx.Client(timeout=10.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True) as client:
        if ats_type == "workday":
            jobs = _fetch_workday_company(company, query=query, city=city, limit=12, client=client)
        elif ats_type == "oraclecloud":
            jobs = _fetch_oracle_company(company, query=query, city=city, limit=20, client=client)
        elif ats_type == "smartrecruiters":
            jobs = _fetch_smartrecruiters_company(company, city=city, limit=15, client=client)
        elif ats_type == "html_vee":
            jobs = _fetch_vee_openings(company, client=client)
        elif ats_type == "html_ecare":
            jobs = _fetch_ecare_openings(company, client=client)

        if not jobs:
            search_city = city.strip() or (company.get("cities") or ["Chennai"])[0]
            role_hint = query.strip() or (company.get("target_roles") or ["Medical Coding"])[0]
            jobs = _search_ddg_exact_postings(company["name"], city=search_city, query=role_hint, limit=8, client=client)

    # Also build guaranteed deep-filtered fallback links so user is never stuck
    target_city = city.strip() or (company.get("cities") or ["Chennai"])[0]
    role_hint = query.strip() or (company.get("target_roles") or ["Medical Coding"])[0]
    deep_links = [
        {"label": f"Direct Career Search ({company['name']})", "url": company.get("careers_url") or company.get("website", "")},
        {"label": f"Naukri Active Jobs ({target_city})", "url": f"https://www.naukri.com/{'-'.join((company['name'] + ' ' + role_hint).lower().split())}-jobs-in-{target_city.lower().replace(' ', '-')}"},
        {"label": f"Indeed Exact Jobs ({target_city})", "url": f"https://in.indeed.com/jobs?q={quote_plus(company['name'] + ' ' + role_hint)}&l={quote_plus(target_city + ', Tamil Nadu')}"},
        {"label": f"LinkedIn Jobs ({target_city})", "url": f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(company['name'])}&location={quote_plus(target_city + ', Tamil Nadu')}"},
        {"label": f"Walk-In Drives ({target_city})", "url": f"https://in.indeed.com/jobs?q={quote_plus(company['name'] + ' walk in ' + target_city)}&l={quote_plus(target_city + ', Tamil Nadu')}"},
    ]

    if profile is not None:
        jobs = [score_job_posting(profile, j, selected_city=city) for j in jobs]
        jobs.sort(key=lambda j: j.get("match_score", 0), reverse=True)

    return {
        "company_id": company.get("id", ""),
        "company_name": company.get("name", ""),
        "count": len(jobs),
        "jobs": jobs,
        "deep_links": [d for d in deep_links if d["url"]],
    }


def collect_live_open_jobs(
    city: str = "",
    query: str = "",
    include_web: bool = False,
) -> list[dict]:
    """Collect live Tamil Nadu job postings across all public ATS feeds."""
    collected: list[dict] = []
    seen_urls: set[str] = set()

    with httpx.Client(timeout=10.0, headers={"User-Agent": BROWSER_UA}, follow_redirects=True) as client:
        for company in CURATED_COMPANIES:
            ats_type = company.get("ats_type")
            items: list[dict] = []
            if ats_type == "workday":
                items = _fetch_workday_company(company, query=query, city=city or "Chennai", limit=8, client=client)
            elif ats_type == "oraclecloud":
                items = _fetch_oracle_company(company, query=query, city=city, limit=20, client=client)
            elif ats_type == "smartrecruiters":
                items = _fetch_smartrecruiters_company(company, city=city, limit=10, client=client)
            elif ats_type == "html_vee":
                items = _fetch_vee_openings(company, client=client)
            elif ats_type == "html_ecare":
                items = _fetch_ecare_openings(company, client=client)

            for item in items:
                url = item.get("apply_url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    collected.append(item)

        for board_item in _fetch_internshala_openings(city=city, client=client):
            url = board_item.get("apply_url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                collected.append(board_item)

        if include_web:
            role_q = query.strip() or "Medical Coding OR B.Pharm OR Pharmacovigilance"
            web_jobs = _search_ddg_exact_postings(
                company_name="",
                city=city or "Chennai",
                query=role_q,
                limit=10,
                client=client,
            )
            for wj in web_jobs:
                url = wj.get("apply_url", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    collected.append(wj)

    return collected


def load_open_jobs_snapshot(snapshot_path: Path | None = None) -> dict:
    path = snapshot_path or DEFAULT_SNAPSHOT_PATH
    if not path.exists():
        return {"updated_at": "", "jobs": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"updated_at": "", "jobs": []}
    except Exception:
        return {"updated_at": "", "jobs": []}


def save_open_jobs_snapshot(jobs: list[dict], snapshot_path: Path | None = None) -> dict:
    path = snapshot_path or DEFAULT_SNAPSHOT_PATH
    payload = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(jobs),
        "jobs": jobs,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload

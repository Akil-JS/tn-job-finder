"""Live web, Wikidata, Wikipedia, and OpenStreetMap discovery for Tamil Nadu employers."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import quote_plus, urlparse

import httpx
from lxml import html as lxml_html

from app.resume_parser import ResumeProfile, score_company
from app.tn_companies import TN_HUBS, build_portal_links

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
OPEN_API_USER_AGENT = "TNJobFinder/1.0 (https://localhost/tn-job-finder; local-tool@example.com)"
OSM_USER_AGENT = "TNJobFinder/1.0 (local-desktop-tool)"

JOB_BOARD_DOMAINS = (
    "naukri.com",
    "indeed.com",
    "in.indeed.com",
    "indeed.co.in",
    "linkedin.com",
    "glassdoor.",
    "foundit.in",
    "simplyhired.",
    "jooble.org",
    "shine.com",
    "tnprivatejobs.tn.gov.in",
    "placementindia.com",
    "ambitionbox.com",
    "apna.co",
    "freshersworld.com",
)

DIRECTORY_HINTS = (
    "top 10",
    "top 5",
    "top 9",
    "list of",
    "best medical coding",
    "justdial.com",
    "sulekha.com",
    "indiamart.com",
    "f6s.com",
    "goodfirms.co",
    "aeroleads.com",
)

DOMAIN_QUERY_TEMPLATES = {
    "medical-coding": "medical coding RCM healthcare companies careers",
    "pharma-clinical": "pharmaceutical clinical research pharmacovigilance companies careers",
    "hospitals-diagnostics": "multi specialty hospitals diagnostic labs careers pharmacist",
    "it-bpm-healthcare": "healthcare BPM medical claims companies careers",
    "all": "medical coding pharma healthcare companies careers",
}

OSM_PLACE_KEYWORDS = {
    "medical-coding": ["hospital", "clinic"],
    "pharma-clinical": ["pharmacy", "hospital"],
    "hospitals-diagnostics": ["hospital", "clinic"],
    "it-bpm-healthcare": ["hospital", "pharmacy"],
    "all": ["hospital", "pharmacy"],
}


def _classify_url(url: str, title: str) -> str:
    host = urlparse(url).netloc.lower()
    low_title = title.lower()
    low_url = url.lower()
    if any(board in host for board in JOB_BOARD_DOMAINS):
        return "job-board"
    if any(hint in low_title or hint in host for hint in DIRECTORY_HINTS):
        return "directory-list"
    if any(tok in low_url for tok in ("career", "jobs", "workday", "greenhouse", "lever", "smartrecruiters", "oraclecloud")):
        return "direct-career"
    return "company-site"


def _detect_cities(text: str, fallback_city: str) -> list[str]:
    low = text.lower()
    found = []
    for hub in TN_HUBS:
        city = hub["city"]
        if city.lower() in low and city not in found:
            found.append(city)
    if "tiruchirappalli" in low and "Trichy" not in found:
        found.append("Trichy")
    if not found and fallback_city:
        found.append(fallback_city)
    return found or ["Tamil Nadu"]


def _infer_domain(text: str, requested_domain: str) -> str:
    if requested_domain and requested_domain != "all":
        return requested_domain
    low = text.lower()
    if any(k in low for k in ("icd-10", "cpt", "hcpcs", "medical coding", "rcm", "medical billing")):
        return "medical-coding"
    if any(k in low for k in ("pharmacovigilance", "clinical research", "pharma", "cro", "biotech")):
        return "pharma-clinical"
    if any(k in low for k in ("hospital", "diagnostic", "clinic", "eye care", "pathology")):
        return "hospitals-diagnostics"
    return "medical-coding"


def _make_id(prefix: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8", errors="ignore")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _parse_ddg_lite(raw_html: str) -> list[dict]:
    doc = lxml_html.fromstring(raw_html)
    results: list[dict] = []
    links = doc.xpath('//a[contains(@class, "result-link")]')
    snippets = doc.xpath('//*[contains(@class, "result-snippet")]')
    for idx, anchor in enumerate(links):
        href = _clean_text(anchor.get("href", ""))
        title = _clean_text(anchor.text_content())
        snippet = _clean_text(snippets[idx].text_content()) if idx < len(snippets) else ""
        if href.startswith("http") and title:
            results.append({"title": title, "url": href, "snippet": snippet})
    return results


def _parse_ddg_html(raw_html: str) -> list[dict]:
    doc = lxml_html.fromstring(raw_html)
    results: list[dict] = []
    for block in doc.xpath('//div[contains(@class, "result")]'):
        anchors = block.xpath('.//a[contains(@class, "result__a")]')
        if not anchors:
            continue
        href = _clean_text(anchors[0].get("href", ""))
        title = _clean_text(anchors[0].text_content())
        snips = block.xpath('.//*[contains(@class, "result__snippet")]')
        snippet = _clean_text(snips[0].text_content()) if snips else ""
        if href.startswith("http") and title:
            results.append({"title": title, "url": href, "snippet": snippet})
    return results


def search_wikidata_tn(
    city: str = "",
    domain: str = "all",
    query: str = "",
    profile: ResumeProfile | None = None,
    limit: int = 10,
    client: httpx.Client | None = None,
) -> list[dict]:
    """Query Wikidata SPARQL for real Tamil Nadu hospitals, pharma & healthcare companies."""
    city_filter = ""
    city_clean = city.strip()
    if city_clean and city_clean.lower() not in ("all", "tamil nadu"):
        safe_city = re.sub(r'[^A-Za-z\s]', "", city_clean)
        if safe_city:
            city_filter = f'FILTER(CONTAINS(LCASE(STR(?cityLabel)), "{safe_city.lower()}") || CONTAINS(LCASE(STR(?itemLabel)), "{safe_city.lower()}"))'

    # Hospitals (Q16917), Pharmaceutical companies (Q507619), Medical centers/orgs
    sparql = f"""
    SELECT DISTINCT ?item ?itemLabel ?cityLabel ?website WHERE {{
      ?item wdt:P17 wd:Q668 .
      ?item wdt:P131* wd:Q1445 .
      VALUES ?type {{ wd:Q16917 wd:Q507619 wd:Q188869 wd:Q4287745 }} .
      ?item wdt:P31 ?type .
      OPTIONAL {{ ?item wdt:P856 ?website . }}
      OPTIONAL {{ ?item wdt:P131 ?city . }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
      {city_filter}
    }} LIMIT {max(limit * 2, 16)}
    """
    own_client = client is None
    if own_client:
        client = httpx.Client(headers={"User-Agent": OPEN_API_USER_AGENT}, timeout=10.0)
    try:
        resp = client.get("https://query.wikidata.org/sparql", params={"query": sparql, "format": "json"})
        if resp.status_code != 200:
            return []
        bindings = resp.json().get("results", {}).get("bindings", [])
    except Exception:
        return []
    finally:
        if own_client:
            client.close()

    results: list[dict] = []
    seen: set[str] = set()
    q_low = query.strip().lower()
    for row in bindings:
        name = _clean_text(row.get("itemLabel", {}).get("value", ""))
        if not name or name.startswith("Q") or name.lower() in seen:
            continue
        city_label = _clean_text(row.get("cityLabel", {}).get("value", "")) or city_clean or "Tamil Nadu"
        city_label = city_label.replace(" district", "").replace(" District", "")
        if q_low and q_low not in f"{name} {city_label}".lower():
            continue
        seen.add(name.lower())

        website = _clean_text(row.get("website", {}).get("value", ""))
        if website and not website.startswith(("http://", "https://")):
            website = "https://" + website
        fallback_search = f"https://www.google.com/search?q={quote_plus(f'{name} {city_label} careers')}"
        careers_url = website or fallback_search
        inferred = _infer_domain(name, domain)

        rec = {
            "id": _make_id("wd", f"{name}-{city_label}"),
            "name": name,
            "full_title": name,
            "domain": inferred,
            "domain_label": "Wikidata Verified TN Organization",
            "cities": [city_label],
            "address_area": f"{city_label}, Tamil Nadu",
            "website": website or fallback_search,
            "careers_url": careers_url,
            "target_roles": ["Pharmacist", "Medical Records / Coding", "Healthcare Associate"],
            "fresher_friendly": True,
            "skills_keywords": ["Hospital & Diagnostics", "B.Pharm", "Clinical Documentation"],
            "notes": f"Open knowledge-graph record in {city_label}, Tamil Nadu (Wikidata).",
            "result_kind": "company-site" if website else "local-facility",
            "source": "wikidata",
            "job_portal_links": build_portal_links(name, city_label, query or "Pharmacist OR Medical Coding"),
        }
        if profile is not None:
            score, matched, reason = score_company(profile, rec, selected_city=city_clean or city_label)
            rec["match_score"] = score
            rec["matched_skills"] = matched
            rec["match_reason"] = reason
        results.append(rec)
        if len(results) >= limit:
            break
    return results


def search_wikipedia_tn(
    query: str,
    city: str = "Chennai",
    domain: str = "all",
    profile: ResumeProfile | None = None,
    limit: int = 6,
    client: httpx.Client | None = None,
) -> list[dict]:
    """Search Wikipedia API for Tamil Nadu healthcare/pharma employers when web search is throttled."""
    term = query.strip() or ("medical coding OR pharmaceutical OR hospital" if domain == "all" else DOMAIN_QUERY_TEMPLATES.get(domain, "hospital").replace("careers", ""))
    city_clean = city.strip() or "Tamil Nadu"
    srsearch = f"{city_clean} {term}".strip()

    own_client = client is None
    if own_client:
        client = httpx.Client(headers={"User-Agent": OPEN_API_USER_AGENT}, timeout=10.0)
    try:
        resp = client.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": srsearch, "format": "json", "srlimit": limit},
        )
        if resp.status_code != 200:
            return []
        hits = resp.json().get("query", {}).get("search", [])
    except Exception:
        return []
    finally:
        if own_client:
            client.close()

    results: list[dict] = []
    for hit in hits:
        title = _clean_text(hit.get("title", ""))
        snippet = _clean_text(re.sub(r"<[^>]+>", "", hit.get("snippet", "")))
        if not title:
            continue
        wiki_url = f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
        cities = _detect_cities(f"{title} {snippet}", city_clean)
        rec = {
            "id": _make_id("wiki", title),
            "name": title,
            "full_title": title,
            "domain": _infer_domain(f"{title} {snippet}", domain),
            "domain_label": "Wikipedia TN Discovery",
            "cities": cities,
            "address_area": f"{', '.join(cities)}, Tamil Nadu",
            "website": wiki_url,
            "careers_url": f"https://www.google.com/search?q={quote_plus(f'{title} {city_clean} careers apply')}",
            "target_roles": ["Medical Coding / Healthcare", "B.Pharm Trainee"],
            "fresher_friendly": True,
            "skills_keywords": ["Hospital & Diagnostics", "B.Pharm", "Medical Coding"],
            "notes": snippet or "Wikipedia reference for Tamil Nadu healthcare/pharma organization.",
            "result_kind": "directory-list",
            "source": "wikipedia",
            "job_portal_links": build_portal_links(title, cities[0], query or "Medical Coding"),
        }
        if profile is not None:
            score, matched, reason = score_company(profile, rec, selected_city=city_clean)
            rec["match_score"] = score
            rec["matched_skills"] = matched
            rec["match_reason"] = reason
        results.append(rec)
    return results


def search_web_companies(
    query: str,
    city: str = "Chennai",
    domain: str = "all",
    profile: ResumeProfile | None = None,
    limit: int = 12,
    client: httpx.Client | None = None,
) -> tuple[list[dict], str]:
    """Run live DuckDuckGo web search, falling back cleanly to open APIs if DDG throttles (202)."""
    base_kw = query.strip() or DOMAIN_QUERY_TEMPLATES.get(domain, DOMAIN_QUERY_TEMPLATES["all"])
    city_label = city.strip() or "Tamil Nadu"
    full_query = f"{base_kw} in {city_label} Tamil Nadu" if "tamil nadu" not in base_kw.lower() else base_kw

    own_client = client is None
    if own_client:
        client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=12.0, follow_redirects=True)

    raw_items: list[dict] = []
    ddg_throttled = False
    try:
        try:
            resp = client.post("https://lite.duckduckgo.com/lite/", data={"q": full_query})
            if resp.status_code == 200 and resp.text:
                raw_items = _parse_ddg_lite(resp.text)
            elif resp.status_code == 202:
                ddg_throttled = True
        except Exception:
            raw_items = []

        if not raw_items and not ddg_throttled:
            try:
                resp2 = client.post("https://html.duckduckgo.com/html/", data={"q": full_query})
                if resp2.status_code == 200 and resp2.text:
                    raw_items = _parse_ddg_html(resp2.text)
                elif resp2.status_code == 202:
                    ddg_throttled = True
            except Exception:
                raw_items = []
    finally:
        if own_client:
            client.close()

    seen_urls: set[str] = set()
    formatted: list[dict] = []
    for item in raw_items:
        url = item["url"]
        norm = url.rstrip("/").lower()
        if norm in seen_urls:
            continue
        seen_urls.add(norm)

        title = item["title"]
        snippet = item["snippet"]
        result_kind = _classify_url(url, title)
        host = urlparse(url).netloc.replace("www.", "")
        inferred_domain = _infer_domain(f"{title} {snippet}", domain)
        cities = _detect_cities(f"{title} {snippet} {url}", city_label)

        candidate_record = {
            "id": _make_id("web", norm),
            "name": title.split("|")[0].split(" - ")[0].strip()[:80] or host,
            "full_title": title,
            "domain": inferred_domain,
            "domain_label": {
                "medical-coding": "Medical Coding & RCM",
                "pharma-clinical": "Pharma / Clinical / PV",
                "hospitals-diagnostics": "Hospitals & Diagnostics",
                "it-bpm-healthcare": "Healthcare BPM",
            }.get(inferred_domain, "Live Discovery"),
            "cities": cities,
            "address_area": f"{', '.join(cities)} ({host})",
            "website": f"https://{host}" if host else url,
            "careers_url": url,
            "target_roles": [query.strip()] if query.strip() else ["Medical Coding / Healthcare Role"],
            "fresher_friendly": any(k in f"{title} {snippet}".lower() for k in ("fresher", "trainee", "entry", "graduate")),
            "skills_keywords": [w for w in ("ICD-10", "CPT", "HCPCS", "Medical Coding", "RCM", "B.Pharm", "Pharmacovigilance", "Hospital") if w.lower() in f"{title} {snippet}".lower()],
            "notes": snippet or f"Discovered via live web search on {host}.",
            "result_kind": result_kind,
            "source": "live-web",
            "job_portal_links": build_portal_links(title.split("|")[0][:40], cities[0], query or "Medical Coding"),
        }
        if profile is not None:
            score, matched, reason = score_company(profile, candidate_record, selected_city=city_label)
            candidate_record["match_score"] = score
            candidate_record["matched_skills"] = matched
            candidate_record["match_reason"] = reason
        formatted.append(candidate_record)
        if len(formatted) >= limit:
            break

    if formatted:
        return formatted, "Live DuckDuckGo web results loaded."

    # Graceful non-bypassing fallback: query open Wikidata & Wikipedia Tamil Nadu data
    wd_items = search_wikidata_tn(city=city_label, domain=domain, query=query, profile=profile, limit=8)
    wiki_items = search_wikipedia_tn(query=query, city=city_label, domain=domain, profile=profile, limit=4)
    combined = wd_items + [w for w in wiki_items if w["name"].lower() not in {x["name"].lower() for x in wd_items}]
    note = (
        "DuckDuckGo temporarily rate-limited automated web search (HTTP 202); showing live Wikidata & Wikipedia Tamil Nadu records plus OpenStreetMap & direct job-portal links."
        if ddg_throttled
        else "Showing live Wikidata & Wikipedia Tamil Nadu records."
    )
    return combined[:limit], note


def search_osm_locations(
    city: str,
    domain: str = "hospitals-diagnostics",
    query: str = "",
    profile: ResumeProfile | None = None,
    limit: int = 8,
    client: httpx.Client | None = None,
) -> list[dict]:
    """Query OpenStreetMap Nominatim for real hospitals/pharmacies/healthcare POIs in any TN city."""
    city_clean = city.strip() or "Salem"
    place_terms = OSM_PLACE_KEYWORDS.get(domain, ["hospital", "pharmacy"])

    own_client = client is None
    if own_client:
        client = httpx.Client(headers={"User-Agent": OSM_USER_AGENT}, timeout=12.0)

    payload: list[dict] = []
    try:
        for term in place_terms:
            search_term = f"{term} in {city_clean}, Tamil Nadu, India"
            resp = client.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": search_term,
                    "format": "jsonv2",
                    "extratags": 1,
                    "addressdetails": 1,
                    "limit": limit,
                },
            )
            if resp.status_code == 200:
                payload.extend(resp.json())
            if len(payload) >= limit:
                break
    except Exception:
        return []
    finally:
        if own_client:
            client.close()

    results: list[dict] = []
    seen_names: set[str] = set()
    for item in payload:
        name = _clean_text(item.get("name") or "")
        if not name:
            display = item.get("display_name", "")
            name = display.split(",")[0].strip()
        norm_name = re.sub(r"[^a-z0-9]", "", name.lower())
        if not name or not norm_name or norm_name in seen_names:
            continue
        seen_names.add(norm_name)

        extratags = item.get("extratags") or {}
        address_info = item.get("address") or {}
        website = extratags.get("website") or extratags.get("contact:website") or ""
        if website and not website.startswith(("http://", "https://")):
            website = "https://" + website
        google_search_url = f"https://www.google.com/search?q={quote_plus(f'{name} {city_clean} careers jobs')}"
        careers_url = website or google_search_url

        detected_city = (
            address_info.get("city")
            or address_info.get("town")
            or address_info.get("state_district")
            or city_clean
        )
        detected_city = detected_city.replace(" District", "").strip()

        record = {
            "id": _make_id("osm", f"{name}-{detected_city}"),
            "name": name,
            "domain": "hospitals-diagnostics" if domain in ("all", "hospitals-diagnostics") else domain,
            "domain_label": "Hospitals & Healthcare POI (OpenStreetMap)",
            "cities": [detected_city],
            "address_area": item.get("display_name", city_clean),
            "website": website or google_search_url,
            "careers_url": careers_url,
            "target_roles": ["Pharmacist", "Medical Records / Coding", "Healthcare Coordinator"],
            "fresher_friendly": True,
            "skills_keywords": ["Hospital & Diagnostics", "B.Pharm", "Healthcare Data Confidentiality"],
            "notes": f"OpenStreetMap facility in {detected_city}. Phone: {extratags.get('phone') or extratags.get('contact:phone') or 'Check via web search'}.",
            "result_kind": "local-facility",
            "source": "osm-local",
            "lat": item.get("lat"),
            "lon": item.get("lon"),
            "job_portal_links": build_portal_links(name, detected_city, "Pharmacist OR Medical"),
        }
        if profile is not None:
            score, matched, reason = score_company(profile, record, selected_city=city_clean)
            record["match_score"] = score
            record["matched_skills"] = matched
            record["match_reason"] = reason
        results.append(record)
        if len(results) >= limit:
            break

    return results


def discover_live(
    city: str = "Chennai",
    domain: str = "medical-coding",
    query: str = "",
    include_osm: bool = True,
    profile: ResumeProfile | None = None,
) -> dict:
    """Run combined live discovery (Web/Wikidata + OpenStreetMap) and return portal shortcuts."""
    web_results, source_note = search_web_companies(query=query, city=city, domain=domain, profile=profile, limit=12)
    osm_results = (
        search_osm_locations(city=city, domain=domain, query=query, profile=profile, limit=8)
        if include_osm
        else []
    )
    role_hint = query.strip() or DOMAIN_QUERY_TEMPLATES.get(domain, "Medical Coding").replace("companies careers", "").strip()
    portal_shortcuts = build_portal_links("", city or "Tamil Nadu", role_hint)
    return {
        "query": query,
        "city": city,
        "domain": domain,
        "source_note": source_note,
        "web_results": web_results,
        "osm_results": osm_results,
        "portal_shortcuts": portal_shortcuts,
    }

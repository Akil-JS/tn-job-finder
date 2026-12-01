"""FastAPI application for Tamil Nadu Job & Company Finder."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.discovery import discover_live
from app.exporter import (
    build_applications_csv,
    build_companies_csv,
    build_workbook_xlsx,
    generate_cover_letter,
)
import app.resume_parser as resume_parser
from app.resume_parser import (
    ResumeProfile,
    get_default_profile,
    load_resume_from_file,
    save_profile,
    score_company,
)
from app.tn_companies import (
    ALL_TN_DISTRICTS,
    DOMAIN_META,
    NEARBY_CITY_MAP,
    TN_HUBS,
    build_portal_links,
    get_enriched_companies,
)
from app.tracker import LocalStore, VALID_STATUSES

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"
PROFILE_CACHE_PATH = DATA_DIR / "profile.json"


class ApplicationCreate(BaseModel):
    company_id: str = ""
    company_name: str
    city: str = "Chennai"
    role: str = "Medical Coding Trainee"
    apply_url: str = ""
    status: str = "To Apply"
    applied_date: str = ""
    follow_up_date: str = ""
    contact_info: str = ""
    notes: str = ""


class ApplicationPatch(BaseModel):
    company_name: Optional[str] = None
    city: Optional[str] = None
    role: Optional[str] = None
    apply_url: Optional[str] = None
    status: Optional[str] = None
    applied_date: Optional[str] = None
    follow_up_date: Optional[str] = None
    contact_info: Optional[str] = None
    notes: Optional[str] = None


class CustomCompanyCreate(BaseModel):
    id: Optional[str] = None
    name: str
    domain: str = "medical-coding"
    cities: list[str] | str = ["Chennai"]
    address_area: str = ""
    website: str = ""
    careers_url: str = ""
    target_roles: list[str] | str = ["Medical Coding Trainee"]
    fresher_friendly: bool = True
    skills_keywords: list[str] | str = []
    notes: str = ""


class CoverLetterRequest(BaseModel):
    company_name: str
    city: str = "Chennai"
    role: str = "Medical Coding Trainee"
    domain: str = "medical-coding"


class TrackerSyncRequest(BaseModel):
    applications: list[dict] = []
    custom_companies: list[dict] = []
    profile: Optional[dict] = None
    force_profile: bool = False


def create_app(data_dir: Path | None = None) -> FastAPI:
    active_data_dir = data_dir or DATA_DIR
    active_uploads_dir = active_data_dir / "uploads"
    active_profile_cache = active_data_dir / "profile.json"
    store = LocalStore(active_data_dir)

    app = FastAPI(title="Tamil Nadu Job & Company Finder", version="1.0.0")

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
        return response

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def _current_profile() -> ResumeProfile:
        return get_default_profile(active_profile_cache)

    def _filter_and_score_companies(
        city: str = "",
        include_nearby: bool = True,
        domain: str = "all",
        q: str = "",
        fresher_only: bool = False,
        min_score: int = 0,
    ) -> list[dict]:
        profile = _current_profile()
        companies = get_enriched_companies(store.list_custom_companies())

        city_clean = city.strip().lower()
        nearby_set: set[str] = set()
        if city_clean and city_clean != "all":
            nearby_set.add(city_clean)
            if include_nearby:
                for nb in NEARBY_CITY_MAP.get(city_clean, []):
                    nearby_set.add(nb.lower())

        query_clean = q.strip().lower()
        results: list[dict] = []

        for comp in companies:
            if domain and domain != "all" and comp.get("domain") != domain:
                continue
            if fresher_only and not comp.get("fresher_friendly"):
                continue

            comp_cities_low = [c.lower() for c in comp.get("cities", [])]
            if nearby_set:
                exact_match = city_clean in comp_cities_low
                nearby_match = any(c in nearby_set for c in comp_cities_low)
                if not exact_match and not nearby_match:
                    continue
                comp["city_match_type"] = "exact" if exact_match else "nearby"
            else:
                comp["city_match_type"] = "all"

            if query_clean:
                searchable = " ".join(
                    [
                        comp.get("name", ""),
                        comp.get("domain_label", ""),
                        comp.get("address_area", ""),
                        " ".join(comp.get("cities", [])),
                        " ".join(comp.get("target_roles", [])),
                        " ".join(comp.get("skills_keywords", [])),
                        comp.get("notes", ""),
                    ]
                ).lower()
                if query_clean not in searchable:
                    continue

            score, matched, reason = score_company(profile, comp, selected_city=city)
            if comp["city_match_type"] == "exact":
                score = min(99, score + 3)
            if score < min_score:
                continue

            comp["match_score"] = score
            comp["matched_skills"] = matched
            comp["match_reason"] = reason
            results.append(comp)

        results.sort(
            key=lambda x: (
                1 if x.get("city_match_type") == "exact" else 0,
                x.get("match_score", 0),
                x.get("name", ""),
            ),
            reverse=True,
        )
        return results

    @app.get("/")
    def index():
        return FileResponse(str(STATIC_DIR / "index.html"))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/meta")
    def get_meta():
        return {
            "hubs": TN_HUBS,
            "districts": ALL_TN_DISTRICTS,
            "domains": DOMAIN_META,
            "statuses": list(VALID_STATUSES),
            "nearby_map": NEARBY_CITY_MAP,
        }

    @app.get("/api/profile")
    def get_profile():
        profile = _current_profile()
        return profile.to_dict()

    @app.post("/api/resume/upload")
    async def upload_resume(file: UploadFile = File(...)):
        filename = Path(file.filename or "resume.pdf").name
        suffix = Path(filename).suffix.lower()
        if suffix not in (".pdf", ".docx", ".txt"):
            raise HTTPException(status_code=400, detail="Unsupported file type. Upload a .pdf, .docx, or .txt resume.")

        active_uploads_dir.mkdir(parents=True, exist_ok=True)
        dest = active_uploads_dir / filename
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)

        try:
            profile = load_resume_from_file(dest)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not parse resume: {exc}") from exc

        save_profile(profile, active_profile_cache)
        return profile.to_dict()

    @app.post("/api/profile/reset")
    def reset_default_profile():
        if active_profile_cache.exists():
            active_profile_cache.unlink()
        profile = get_default_profile(active_profile_cache)
        return profile.to_dict()

    @app.get("/api/companies")
    def list_companies(
        city: str = Query(default=""),
        include_nearby: bool = Query(default=True),
        domain: str = Query(default="all"),
        q: str = Query(default=""),
        fresher_only: bool = Query(default=False),
        min_score: int = Query(default=0, ge=0, le=100),
    ):
        companies = _filter_and_score_companies(
            city=city,
            include_nearby=include_nearby,
            domain=domain,
            q=q,
            fresher_only=fresher_only,
            min_score=min_score,
        )
        role_hint = q.strip() or ("Medical Coding" if domain in ("all", "medical-coding") else DOMAIN_META.get(domain, {}).get("short", "Healthcare"))
        return {
            "count": len(companies),
            "companies": companies,
            "portal_shortcuts": build_portal_links("", city or "Tamil Nadu", role_hint),
        }

    @app.post("/api/companies/custom")
    def add_custom_company(payload: CustomCompanyCreate):
        if not payload.name.strip():
            raise HTTPException(status_code=400, detail="Company name is required.")
        record = store.add_custom_company(payload.model_dump())
        return record

    @app.delete("/api/companies/custom/{company_id}")
    def remove_custom_company(company_id: str):
        deleted = store.delete_custom_company(company_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Custom company not found.")
        return {"deleted": True, "id": company_id}

    @app.get("/api/discover")
    def live_discover(
        city: str = Query(default="Chennai"),
        domain: str = Query(default="medical-coding"),
        q: str = Query(default=""),
        include_osm: bool = Query(default=True),
    ):
        profile = _current_profile()
        return discover_live(
            city=city,
            domain=domain,
            query=q,
            include_osm=include_osm,
            profile=profile,
        )

    @app.get("/api/applications")
    def get_applications():
        items = store.list_applications()
        return {"count": len(items), "applications": items}

    @app.post("/api/applications")
    def create_application(payload: ApplicationCreate):
        if not payload.company_name.strip():
            raise HTTPException(status_code=400, detail="Company name is required.")
        return store.create_application(payload.model_dump())

    @app.patch("/api/applications/{app_id}")
    def patch_application(app_id: str, payload: ApplicationPatch):
        updated = store.update_application(app_id, payload.model_dump(exclude_unset=True))
        if updated is None:
            raise HTTPException(status_code=404, detail="Application entry not found.")
        return updated

    @app.delete("/api/applications/{app_id}")
    def delete_application(app_id: str):
        if not store.delete_application(app_id):
            raise HTTPException(status_code=404, detail="Application entry not found.")
        return {"deleted": True, "id": app_id}

    @app.post("/api/tracker/sync")
    def sync_tracker(payload: TrackerSyncRequest):
        merged_apps = store.merge_applications(payload.applications)
        merged_custom = store.merge_custom_companies(payload.custom_companies)
        active_profile = _current_profile()
        should_restore_profile = bool(payload.profile) and (
            payload.force_profile
            or (not active_profile_cache.exists() and not resume_parser.DEFAULT_RESUME_PATH.exists())
        )
        if should_restore_profile:
            try:
                allowed_fields = set(ResumeProfile.__dataclass_fields__.keys())
                clean_profile = {k: v for k, v in payload.profile.items() if k in allowed_fields}
                restored = ResumeProfile(**clean_profile)
                save_profile(restored, active_profile_cache)
                active_profile = restored
            except Exception:
                pass
        return {
            "applications": merged_apps,
            "custom_companies": merged_custom,
            "profile": active_profile.to_dict(),
        }

    @app.post("/api/cover-letter")
    def create_cover_letter(payload: CoverLetterRequest):
        if not payload.company_name.strip():
            raise HTTPException(status_code=400, detail="Company name is required.")
        profile = _current_profile()
        return generate_cover_letter(
            profile=profile,
            company_name=payload.company_name.strip(),
            city=payload.city,
            role=payload.role,
            domain=payload.domain,
        )

    @app.get("/api/export/xlsx")
    def export_xlsx(
        city: str = Query(default=""),
        include_nearby: bool = Query(default=True),
        domain: str = Query(default="all"),
        q: str = Query(default=""),
        fresher_only: bool = Query(default=False),
    ):
        companies = _filter_and_score_companies(
            city=city,
            include_nearby=include_nearby,
            domain=domain,
            q=q,
            fresher_only=fresher_only,
        )
        applications = store.list_applications()
        profile = _current_profile()
        blob = build_workbook_xlsx(companies, applications, profile)
        return Response(
            content=blob,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="TamilNadu_Job_Companies_Export.xlsx"'},
        )

    @app.get("/api/export/csv")
    def export_csv(
        kind: str = Query(default="companies"),
        city: str = Query(default=""),
        include_nearby: bool = Query(default=True),
        domain: str = Query(default="all"),
        q: str = Query(default=""),
        fresher_only: bool = Query(default=False),
    ):
        if kind == "applications":
            blob = build_applications_csv(store.list_applications())
            fname = "TN_Application_Tracker.csv"
        else:
            companies = _filter_and_score_companies(
                city=city,
                include_nearby=include_nearby,
                domain=domain,
                q=q,
                fresher_only=fresher_only,
            )
            blob = build_companies_csv(companies)
            fname = "TN_Matched_Companies.csv"
        return Response(
            content=blob,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    return app


app = create_app()

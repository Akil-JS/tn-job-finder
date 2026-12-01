"""Local JSON persistence for job application tracker and user-saved companies."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

VALID_STATUSES = ("To Apply", "Applied", "Follow-up", "Interview", "Offer", "Archived")


class LocalStore:
    """Simple atomic-write JSON store for applications and custom companies."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.apps_path = self.data_dir / "applications.json"
        self.custom_path = self.data_dir / "custom_companies.json"

    def _read_list(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _write_list(self, path: Path, items: list[dict]) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    # --- Applications CRUD ---
    def list_applications(self) -> list[dict]:
        apps = self._read_list(self.apps_path)
        return sorted(apps, key=lambda a: a.get("updated_at", ""), reverse=True)

    def create_application(self, payload: dict) -> dict:
        apps = self._read_list(self.apps_path)
        now = datetime.now().isoformat(timespec="seconds")
        status = payload.get("status") or "To Apply"
        if status not in VALID_STATUSES:
            status = "To Apply"
        record = {
            "id": f"app-{uuid.uuid4().hex[:8]}",
            "company_id": (payload.get("company_id") or "").strip(),
            "company_name": (payload.get("company_name") or "").strip(),
            "city": (payload.get("city") or "Chennai").strip(),
            "role": (payload.get("role") or "Medical Coding Trainee").strip(),
            "apply_url": (payload.get("apply_url") or "").strip(),
            "status": status,
            "applied_date": (payload.get("applied_date") or (now[:10] if status == "Applied" else "")).strip(),
            "follow_up_date": (payload.get("follow_up_date") or "").strip(),
            "contact_info": (payload.get("contact_info") or "").strip(),
            "notes": (payload.get("notes") or "").strip(),
            "created_at": now,
            "updated_at": now,
        }
        apps.append(record)
        self._write_list(self.apps_path, apps)
        return record

    def update_application(self, app_id: str, patch: dict) -> dict | None:
        apps = self._read_list(self.apps_path)
        for item in apps:
            if item.get("id") == app_id:
                for field in ("company_name", "city", "role", "apply_url", "status", "applied_date", "follow_up_date", "contact_info", "notes"):
                    if field in patch and patch[field] is not None:
                        val = str(patch[field]).strip()
                        if field == "status" and val not in VALID_STATUSES:
                            continue
                        item[field] = val
                if item.get("status") == "Applied" and not item.get("applied_date"):
                    item["applied_date"] = datetime.now().strftime("%Y-%m-%d")
                item["updated_at"] = datetime.now().isoformat(timespec="seconds")
                self._write_list(self.apps_path, apps)
                return item
        return None

    def delete_application(self, app_id: str) -> bool:
        apps = self._read_list(self.apps_path)
        filtered = [a for a in apps if a.get("id") != app_id]
        if len(filtered) == len(apps):
            return False
        self._write_list(self.apps_path, filtered)
        return True

    def merge_applications(self, incoming: list[dict]) -> list[dict]:
        """Merge browser-saved applications with server applications without duplicating IDs."""
        existing = {a.get("id"): a for a in self._read_list(self.apps_path) if a.get("id")}
        for item in incoming:
            if not isinstance(item, dict):
                continue
            name = str(item.get("company_name") or "").strip()
            if not name:
                continue
            app_id = str(item.get("id") or f"app-{uuid.uuid4().hex[:8]}").strip()
            status = str(item.get("status") or "To Apply").strip()
            if status not in VALID_STATUSES:
                status = "To Apply"
            now = datetime.now().isoformat(timespec="seconds")
            normalized = {
                "id": app_id,
                "company_id": str(item.get("company_id") or "").strip(),
                "company_name": name,
                "city": str(item.get("city") or "Chennai").strip(),
                "role": str(item.get("role") or "Medical Coding Trainee").strip(),
                "apply_url": str(item.get("apply_url") or "").strip(),
                "status": status,
                "applied_date": str(item.get("applied_date") or "").strip(),
                "follow_up_date": str(item.get("follow_up_date") or "").strip(),
                "contact_info": str(item.get("contact_info") or "").strip(),
                "notes": str(item.get("notes") or "").strip(),
                "created_at": str(item.get("created_at") or now).strip(),
                "updated_at": str(item.get("updated_at") or now).strip(),
            }
            cur = existing.get(app_id)
            if cur is None or normalized["updated_at"] >= cur.get("updated_at", ""):
                existing[app_id] = normalized
        merged = sorted(existing.values(), key=lambda a: a.get("updated_at", ""), reverse=True)
        self._write_list(self.apps_path, merged)
        return merged

    # --- Custom Companies CRUD ---
    def list_custom_companies(self) -> list[dict]:
        return self._read_list(self.custom_path)

    def add_custom_company(self, payload: dict) -> dict:
        items = self._read_list(self.custom_path)
        name = (payload.get("name") or "").strip()
        cities_raw = payload.get("cities") or []
        if isinstance(cities_raw, str):
            cities = [c.strip() for c in cities_raw.split(",") if c.strip()]
        else:
            cities = [str(c).strip() for c in cities_raw if str(c).strip()]
        if not cities:
            cities = ["Chennai"]

        roles_raw = payload.get("target_roles") or []
        if isinstance(roles_raw, str):
            roles = [r.strip() for r in roles_raw.split(",") if r.strip()]
        else:
            roles = [str(r).strip() for r in roles_raw if str(r).strip()]
        if not roles:
            roles = ["Medical Coding Trainee"]

        skills_raw = payload.get("skills_keywords") or []
        if isinstance(skills_raw, str):
            skills = [s.strip() for s in skills_raw.split(",") if s.strip()]
        else:
            skills = [str(s).strip() for s in skills_raw if str(s).strip()]

        record = {
            "id": payload.get("id") or f"custom-{uuid.uuid4().hex[:8]}",
            "name": name,
            "domain": payload.get("domain") or "medical-coding",
            "cities": cities,
            "address_area": (payload.get("address_area") or ", ".join(cities)).strip(),
            "website": (payload.get("website") or "").strip(),
            "careers_url": (payload.get("careers_url") or payload.get("website") or "").strip(),
            "target_roles": roles,
            "fresher_friendly": bool(payload.get("fresher_friendly", True)),
            "work_modes": payload.get("work_modes") or ["On-site"],
            "skills_keywords": skills or ["ICD-10", "Medical Coding", "B.Pharm"],
            "notes": (payload.get("notes") or "Saved custom Tamil Nadu employer.").strip(),
            "source": "custom",
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        # Replace if same ID exists
        items = [x for x in items if x.get("id") != record["id"]]
        items.append(record)
        self._write_list(self.custom_path, items)
        return record

    def delete_custom_company(self, company_id: str) -> bool:
        items = self._read_list(self.custom_path)
        filtered = [x for x in items if x.get("id") != company_id]
        if len(filtered) == len(items):
            return False
        self._write_list(self.custom_path, filtered)
        return True

    def merge_custom_companies(self, incoming: list[dict]) -> list[dict]:
        """Merge browser-saved custom companies into local store."""
        existing = {c.get("id"): c for c in self._read_list(self.custom_path) if c.get("id")}
        for item in incoming:
            if not isinstance(item, dict) or not str(item.get("name") or "").strip():
                continue
            saved = self.add_custom_company(item)
            existing[saved["id"]] = saved
        merged = list(existing.values())
        self._write_list(self.custom_path, merged)
        return merged

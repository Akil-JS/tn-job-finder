/**
 * TN Career Studio — Responsive B.Pharm & Healthcare Webapp Controller
 * Handles Exact Job Postings, B.Pharm AI Copilot (Gemini + Built-In Coach),
 * TN Company Directory + Exact Lookup, Live Web & OSM Discovery,
 * Job Fit & Tailored .docx Kit, Cloud-Synced Tracker, Mobile Drawer & Bottom Nav,
 * and Theme Studio.
 */

const STORAGE_APPS = "tnjf_applications_v1";
const STORAGE_CUSTOM = "tnjf_custom_companies_v1";
const STORAGE_PROFILE = "tnjf_candidate_profile_v1";
const STORAGE_THEME = "tnjf_theme_prefs_v1";
const STORAGE_SCHEME = "color-scheme";
const SESSION_GEMINI_KEY = "tnjf_gemini_api_key";

const VIEW_META = {
  jobs: {
    heading: "Exact Tamil Nadu Job Postings",
    title: "Open Job Postings | TN B.Pharm Career Studio",
    subtitlePrefix: "Direct job requisitions matched to ",
  },
  copilot: {
    heading: "B.Pharm AI Career Copilot",
    title: "B.Pharm AI Copilot | TN Career Studio",
    subtitlePrefix: "Personalized B.Pharm, PV, QA/QC & coding coaching for ",
  },
  directory: {
    heading: "TN Company Directory",
    title: "TN Company Directory | TN Career Studio",
    subtitlePrefix: "Verified Tamil Nadu employers with exact job lookup for ",
  },
  discovery: {
    heading: "Live Web & Map Search",
    title: "Live Web & Map Search | TN Career Studio",
    subtitlePrefix: "Search live web openings & OpenStreetMap facilities for ",
  },
  analyzer: {
    heading: "Job Fit & Tailored Application Kit",
    title: "Job Fit Analyzer | TN Career Studio",
    subtitlePrefix: "Analyze job descriptions & generate tailored .docx cover letters for ",
  },
  tracker: {
    heading: "Application Tracker",
    title: "Application Tracker | TN Career Studio",
    subtitlePrefix: "Track applied jobs, interviews, and HR follow-ups for ",
  },
  prep: {
    heading: "Follow-Up Alerts & Interview Prep",
    title: "Interview & Follow-Ups | TN Career Studio",
    subtitlePrefix: "Follow-up alerts and B.Pharm Q&A practice tailored to ",
  },
};

const state = {
  activeView: "jobs",
  meta: null,
  profile: null,
  geminiConfigured: false,
  jobs: [],
  jobsUpdatedAt: "",
  companies: [],
  portalShortcuts: {},
  applications: [],
  discovery: { web_results: [], osm_results: [] },
  followupAlerts: [],
  interviewBank: {},
  copilotHistory: [],
  lastFitAnalysis: null,
  statusOptions: ["To Apply", "Applied", "Follow-up", "Interview", "Offer", "Archived"],
};

const $ = (id) => document.getElementById(id);

function readStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors
  }
}

function safeHttpUrl(raw) {
  if (!raw || typeof raw !== "string") return null;
  try {
    const parsed = new URL(raw, window.location.origin);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {
    return null;
  }
  return null;
}

function announce(message) {
  const live = $("live-status");
  if (!live) return;
  live.textContent = "";
  requestAnimationFrame(() => {
    live.textContent = message;
  });
}

let toastTimer = null;
function showToast(message) {
  announce(message);
  const banner = $("toast-banner");
  if (!banner) return;
  banner.textContent = message;
  banner.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    banner.hidden = true;
  }, 3600);
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const payload = await res.json();
      if (payload?.detail) detail = payload.detail;
    } catch {
      // Ignore JSON parse error
    }
    throw new Error(detail);
  }
  return res.json();
}

function createEl(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function createExternalLink(label, href, className = "btn btn-secondary btn-sm") {
  const safe = safeHttpUrl(href);
  if (!safe) return null;
  const link = document.createElement("a");
  link.className = className;
  link.href = safe;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = label;
  return link;
}

function getFilterValues() {
  return {
    city: ($("city-input")?.value || "").trim(),
    domain: $("domain-select")?.value || "all",
    q: ($("keyword-input")?.value || "").trim(),
    includeNearby: $("nearby-checkbox")?.checked !== false,
    fresherOnly: Boolean($("fresher-checkbox")?.checked),
    walkinOnly: Boolean($("walkin-checkbox")?.checked),
  };
}

function buildFilterParams({ forJobs = false } = {}) {
  const vals = getFilterValues();
  const params = new URLSearchParams();
  if (vals.city) params.set("city", vals.city);
  params.set("include_nearby", String(vals.includeNearby));
  if (vals.domain) params.set("domain", vals.domain);
  if (vals.q) params.set("q", vals.q);
  params.set("fresher_only", String(vals.fresherOnly));
  if (forJobs) {
    params.set("walkin_only", String(vals.walkinOnly));
  }
  return params;
}

function updateFilterSummaryBadge() {
  const badge = $("filter-summary-badge");
  if (!badge) return;
  const vals = getFilterValues();
  const parts = [vals.city || "All TN"];
  if (vals.domain && vals.domain !== "all") parts.push(vals.domain.replace(/-/g, " "));
  if (vals.q) parts.push(`"${vals.q}"`);
  badge.textContent = parts.join(" · ");
}

function syncExportLinks() {
  const params = buildFilterParams();
  const xlsxUrl = `/api/export/xlsx?${params.toString()}`;
  const jobsXlsx = $("jobs-export-xlsx-link");
  const dirXlsx = $("export-xlsx-link");
  const csvParams = new URLSearchParams(params);
  csvParams.set("kind", "companies");
  const dirCsv = $("export-csv-link");

  if (jobsXlsx) jobsXlsx.href = xlsxUrl;
  if (dirXlsx) dirXlsx.href = xlsxUrl;
  if (dirCsv) dirCsv.href = `/api/export/csv?${csvParams.toString()}`;
}

/* ---------------- Theme Studio & Luminance Contrast ---------------- */

function hexToContrastText(hex) {
  if (!/^#[0-9a-f]{6}$/i.test(hex)) return "#ffffff";
  const r = parseInt(hex.slice(1, 3), 16) / 255;
  const g = parseInt(hex.slice(3, 5), 16) / 255;
  const b = parseInt(hex.slice(5, 7), 16) / 255;
  const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  return lum > 0.17913 ? "#06181f" : "#ffffff";
}

function getSystemColorScheme() {
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function updateSystemThemeLabel() {
  const label = $("theme-system-label");
  if (!label) return;
  const current = getSystemColorScheme();
  label.textContent = `System default (${current === "dark" ? "Dark" : "Light"})`;
}

function applyThemeFromStorage() {
  const root = document.documentElement;
  const metaScheme = document.querySelector('meta[name="color-scheme"]');
  let savedScheme = null;
  try {
    savedScheme = localStorage.getItem(STORAGE_SCHEME);
  } catch {
    savedScheme = null;
  }

  const mode = savedScheme === "light" || savedScheme === "dark" ? savedScheme : "system";
  if (metaScheme) {
    metaScheme.content = mode === "system" ? "light dark" : mode;
  }

  document.querySelectorAll('input[name="theme-mode"]').forEach((radio) => {
    radio.checked = radio.value === mode;
  });

  const prefs = readStorage(STORAGE_THEME, {});
  if (prefs.accent) {
    const accentText = prefs.accentText || hexToContrastText(prefs.accent);
    root.style.setProperty("--user-accent", prefs.accent);
    root.style.setProperty("--user-accent-text", accentText);
    root.dataset.customAccent = "true";
    const picker = $("custom-accent-picker");
    if (picker && /^#[0-9a-f]{6}$/i.test(prefs.accent)) {
      picker.value = prefs.accent;
    }
  } else {
    root.style.removeProperty("--user-accent");
    root.style.removeProperty("--user-accent-text");
    delete root.dataset.customAccent;
    const picker = $("custom-accent-picker");
    if (picker) picker.value = "#0d5c63";
  }

  const normalizedAccent = (prefs.accent || "").toLowerCase();
  document.querySelectorAll(".swatch-btn[data-accent]").forEach((btn) => {
    const isSelected = btn.dataset.accent?.toLowerCase() === normalizedAccent;
    btn.setAttribute("aria-pressed", String(isSelected));
  });

  if (prefs.density === "compact") root.dataset.density = "compact";
  else delete root.dataset.density;
  if ($("density-select")) {
    $("density-select").value = prefs.density === "compact" ? "compact" : "comfortable";
  }

  if (prefs.radius === "sharp" || prefs.radius === "pill") root.dataset.radius = prefs.radius;
  else delete root.dataset.radius;
  if ($("radius-select")) {
    $("radius-select").value =
      prefs.radius === "sharp" || prefs.radius === "pill" ? prefs.radius : "rounded";
  }
}

function initThemeStudio() {
  updateSystemThemeLabel();
  applyThemeFromStorage();

  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    updateSystemThemeLabel();
  });

  document.querySelectorAll('input[name="theme-mode"]').forEach((radio) => {
    radio.addEventListener("change", () => {
      const val = radio.value;
      try {
        if (val === "system") localStorage.removeItem(STORAGE_SCHEME);
        else localStorage.setItem(STORAGE_SCHEME, val);
      } catch {
        // Ignore storage error
      }
      applyThemeFromStorage();
      showToast(`Appearance set to ${val}`);
    });
  });

  const setAccent = (hex) => {
    const prefs = readStorage(STORAGE_THEME, {});
    prefs.accent = hex;
    prefs.accentText = hexToContrastText(hex);
    writeStorage(STORAGE_THEME, prefs);
    applyThemeFromStorage();
  };

  document.querySelectorAll(".swatch-btn[data-accent]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.accent) {
        setAccent(btn.dataset.accent);
        showToast("Accent color updated");
      }
    });
  });

  const customPicker = $("custom-accent-picker");
  customPicker?.addEventListener("input", () => {
    setAccent(customPicker.value);
  });

  $("density-select")?.addEventListener("change", (e) => {
    const prefs = readStorage(STORAGE_THEME, {});
    if (e.target.value === "compact") prefs.density = "compact";
    else delete prefs.density;
    writeStorage(STORAGE_THEME, prefs);
    applyThemeFromStorage();
    showToast(`Density set to ${e.target.value}`);
  });

  $("radius-select")?.addEventListener("change", (e) => {
    const prefs = readStorage(STORAGE_THEME, {});
    if (e.target.value === "sharp" || e.target.value === "pill") prefs.radius = e.target.value;
    else delete prefs.radius;
    writeStorage(STORAGE_THEME, prefs);
    applyThemeFromStorage();
    showToast(`Corners set to ${e.target.value}`);
  });

  $("reset-theme-btn")?.addEventListener("click", () => {
    try {
      localStorage.removeItem(STORAGE_THEME);
      localStorage.removeItem(STORAGE_SCHEME);
    } catch {
      // Ignore
    }
    applyThemeFromStorage();
    showToast("Theme reset to default");
  });

  $("open-theme-btn")?.addEventListener("click", () => {
    $("theme-dialog")?.showModal();
  });
}

/* ---------------- Navigation, Mobile Bottom Tabs & Drawer ---------------- */

function cloneNavIntoDrawer() {
  const desktopList = $("desktop-nav-list");
  const mobileList = $("mobile-nav-list");
  if (!desktopList || !mobileList) return;
  mobileList.replaceChildren();
  desktopList.querySelectorAll("li").forEach((li) => {
    const clone = li.cloneNode(true);
    clone.querySelectorAll("[id]").forEach((el) => {
      if (el.id.startsWith("nav-count-")) {
        el.dataset.navBadge = el.id.replace("nav-count-", "");
      }
      el.removeAttribute("id");
    });
    mobileList.appendChild(clone);
  });
}

function syncNavBadges() {
  const counts = {
    jobs: state.jobs.length,
    companies: state.companies.length,
    discovery: (state.discovery.web_results?.length || 0) + (state.discovery.osm_results?.length || 0),
    tracker: state.applications.length,
    alerts: state.followupAlerts.length,
  };

  Object.entries(counts).forEach(([key, val]) => {
    const desktopBadge = $(`nav-count-${key}`);
    if (desktopBadge) {
      desktopBadge.textContent = String(val);
      if (key === "alerts") desktopBadge.hidden = val === 0;
    }
    document.querySelectorAll(`[data-nav-badge="${key}"]`).forEach((cloneBadge) => {
      cloneBadge.textContent = String(val);
      if (key === "alerts") cloneBadge.hidden = val === 0;
    });
  });

  if ($("kpi-jobs")) $("kpi-jobs").textContent = String(counts.jobs);
  if ($("kpi-companies")) $("kpi-companies").textContent = String(counts.companies);
  if ($("kpi-apps-total")) $("kpi-apps-total").textContent = String(counts.tracker);
  if ($("kpi-followups")) $("kpi-followups").textContent = String(counts.alerts);
}

function switchView(viewId, { focusHeading = false } = {}) {
  if (!VIEW_META[viewId]) return;
  state.activeView = viewId;

  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.hidden = sec.id !== `view-${viewId}`;
  });

  document.querySelectorAll("[data-view]").forEach((btn) => {
    if (btn.dataset.view === viewId) {
      btn.setAttribute("aria-current", "page");
    } else {
      btn.removeAttribute("aria-current");
    }
  });

  const info = VIEW_META[viewId];
  const heading = $("main-heading");
  const sub = $("topbar-subtitle");
  if (heading) heading.textContent = info.heading;
  document.title = info.title;
  if (sub && state.profile?.name) {
    sub.textContent = `${info.subtitlePrefix}${state.profile.name}'s profile`;
  }

  if (focusHeading && heading) {
    heading.focus({ preventScroll: true });
  }
}

function initNavigationAndDrawer() {
  cloneNavIntoDrawer();

  const drawer = $("mobile-nav-drawer");
  const openBtn = $("drawer-open");
  const closeBtn = $("drawer-close");
  const scroller = drawer?.querySelector(".Drawer-scroller");
  const sheet = drawer?.querySelector(".Drawer-sheet");
  const reducedMotionMq = window.matchMedia("(prefers-reduced-motion: reduce)");

  let drawerHasBeenVisible = false;

  const closeDrawer = () => {
    if (!drawer?.open) return;
    if (!scroller || reducedMotionMq.matches) {
      drawer.close();
      return;
    }
    scroller.scrollTo({ left: scroller.scrollWidth, behavior: "smooth" });
    setTimeout(() => {
      if (drawer.open) drawer.close();
    }, 320);
  };

  if (drawer && openBtn && scroller && sheet) {
    if (!CSS.supports("animation-timeline: scroll()")) {
      scroller.addEventListener("scroll", () => {
        const width = sheet.offsetWidth || 1;
        const progress = Math.max(0, Math.min(1, 1 - scroller.scrollLeft / width));
        drawer.style.setProperty("--drawer-backdrop", progress.toFixed(3));
      });
    }

    const visibleThreshold = 1 / Math.max(320, window.innerWidth);
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.intersectionRatio > visibleThreshold) {
            drawerHasBeenVisible = true;
          } else if (drawer.open && drawerHasBeenVisible) {
            drawer.close();
          }
        }
      },
      { root: scroller, threshold: [0, visibleThreshold] }
    );
    observer.observe(sheet);

    openBtn.addEventListener("click", () => {
      drawerHasBeenVisible = false;
      openBtn.setAttribute("aria-expanded", "true");
      drawer.showModal();
      const behavior = reducedMotionMq.matches ? "instant" : "smooth";

      if (CSS.supports("scroll-initial-target", "nearest")) {
        scroller.scrollTo({ left: 0, behavior });
      } else {
        // Two animation frames required before jump-scroll to commit initial snapped state
        scroller.scrollTo({ left: scroller.scrollWidth, behavior: "instant" });
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            scroller.scrollTo({ left: 0, behavior });
          });
        });
      }
    });

    closeBtn?.addEventListener("click", closeDrawer);

    scroller.addEventListener("click", (e) => {
      if (e.target === scroller) closeDrawer();
    });

    drawer.addEventListener("cancel", (e) => {
      e.preventDefault();
      closeDrawer();
    });

    drawer.addEventListener("close", () => {
      drawer.returnValue = "";
      drawerHasBeenVisible = false;
      openBtn.setAttribute("aria-expanded", "false");
    });

    $("drawer-resume-btn")?.addEventListener("click", () => {
      closeDrawer();
      renderProfile();
      $("resume-dialog")?.showModal();
    });

    $("drawer-theme-btn")?.addEventListener("click", () => {
      closeDrawer();
      $("theme-dialog")?.showModal();
    });
  }

  document.addEventListener("click", (e) => {
    const navBtn = e.target.closest("[data-view]");
    if (!navBtn) return;
    switchView(navBtn.dataset.view, { focusHeading: true });
    if (drawer?.open) closeDrawer();
  });

  // Compact mobile default: collapse search drawer initially below 720px so job cards appear immediately
  const filterDetails = $("filter-details");
  if (filterDetails && window.innerWidth < 720) {
    filterDetails.open = false;
  }
}

/* ---------------- Profile, Metadata & Quick Hub / Track Chips ---------------- */

function renderProfile() {
  const p = state.profile;
  if (!p) return;

  if ($("sidebar-name")) $("sidebar-name").textContent = p.name || "Candidate";
  if ($("sidebar-level")) $("sidebar-level").textContent = p.experience_level || "Fresher";
  if ($("sidebar-headline")) $("sidebar-headline").textContent = p.headline || "";
  if ($("sidebar-city")) {
    $("sidebar-city").textContent = p.preferred_city
      ? `Target base: ${p.preferred_city}, Tamil Nadu`
      : "Tamil Nadu Statewide";
  }

  const skillBox = $("sidebar-skills");
  if (skillBox) {
    skillBox.replaceChildren();
    (p.skills || []).slice(0, 6).forEach((skill) => {
      skillBox.appendChild(createEl("span", "skill-chip", skill));
    });
  }

  const info = VIEW_META[state.activeView];
  if ($("topbar-subtitle") && info) {
    $("topbar-subtitle").textContent = `${info.subtitlePrefix}${p.name || "candidate"}'s profile`;
  }

  const detailsBox = $("resume-details-box");
  if (detailsBox) {
    detailsBox.replaceChildren();
    const rows = [
      ["Candidate", p.name || "—"],
      ["Headline", p.headline || "—"],
      ["Education", Array.isArray(p.education) ? p.education.join(" · ") : (p.education || "—")],
      ["Preferred Hub", p.preferred_city || "Salem / Mettur"],
      ["Email", p.email || "(Added locally when resume uploaded)"],
      ["Skills", (p.skills || []).join(", ") || "—"],
      ["Source", p.source_file || "Built-in starter profile"],
    ];
    rows.forEach(([label, val]) => {
      const line = createEl("p", "job-card-meta");
      const strong = createEl("strong", "", `${label}: `);
      line.append(strong, document.createTextNode(val));
      detailsBox.appendChild(line);
    });
  }
}

function updateHubButtonPressed() {
  const cityVal = ($("city-input")?.value || "").trim().toLowerCase();
  document.querySelectorAll(".chip-btn[data-city]").forEach((btn) => {
    const target = (btn.dataset.city || "").trim().toLowerCase();
    btn.setAttribute("aria-pressed", String(cityVal === target));
  });
  updateFilterSummaryBadge();
}

function updateTrackButtonPressed() {
  const domVal = $("domain-select")?.value || "all";
  const kwVal = ($("keyword-input")?.value || "").trim().toLowerCase();
  document.querySelectorAll(".track-chip-btn[data-domain]").forEach((btn) => {
    const matchDom = (btn.dataset.domain || "all") === domVal;
    const matchKw = (btn.dataset.q || "").toLowerCase() === kwVal;
    btn.setAttribute("aria-pressed", String(matchDom && matchKw));
  });
}

function renderMetaDatalist() {
  const dl = $("tn-places-list");
  if (!dl || !state.meta) return;
  dl.replaceChildren();
  const seen = new Set();
  [...(state.meta.hubs || []), ...(state.meta.districts || [])].forEach((place) => {
    if (!place || seen.has(place)) return;
    seen.add(place);
    const opt = document.createElement("option");
    opt.value = place;
    dl.appendChild(opt);
  });
}

function updateGeminiStatusUI() {
  const pill = $("gemini-status-pill");
  const copilotBadge = $("copilot-mode-badge");
  const hasSessionKey = Boolean(($("gemini-key-input")?.value || "").trim());
  const ready = state.geminiConfigured || hasSessionKey;

  if (pill) {
    pill.textContent = ready ? "Gemini AI Ready" : "Built-In Coach Ready";
    pill.className = ready ? "badge badge-accent" : "badge";
  }
  if (copilotBadge) {
    copilotBadge.textContent = ready
      ? "Gemini B.Pharm AI Ready"
      : "Offline B.Pharm Coach (Set Render GEMINI_API_KEY or Session Key)";
    copilotBadge.className = ready ? "badge badge-accent" : "badge badge-warn";
  }
}

/* ---------------- Jobs View & Per-Company Exact Jobs Modal ---------------- */

function renderPortalShortcuts() {
  const box = $("portal-shortcuts");
  if (!box) return;
  box.replaceChildren();
  const labels = {
    naukri: "Naukri ↗",
    indeed: "Indeed ↗",
    linkedin: "LinkedIn ↗",
    foundit: "Foundit ↗",
    walkin: "Walk-In Drives ↗",
    hr_lookup: "HR Recruiters ↗",
    tn_private_jobs: "TN Govt Jobs ↗",
  };
  const shortcuts = state.portalShortcuts || {};
  Object.entries(shortcuts).forEach(([key, url]) => {
    const a = createExternalLink(labels[key] || `${key} ↗`, url, "btn btn-ghost btn-sm");
    if (a) box.appendChild(a);
  });
}

function openCoverLetterDialog({ company_name = "", city = "", role = "", domain = "medical-coding" } = {}) {
  if ($("cover-company")) $("cover-company").value = company_name;
  if ($("cover-city")) $("cover-city").value = city || ($("city-input")?.value || "Chennai");
  if ($("cover-role")) $("cover-role").value = role || "Medical Coding Trainee";
  if ($("cover-domain")) $("cover-domain").value = domain || "medical-coding";
  $("cover-dialog")?.showModal();
  generateCoverLetterDraft();
}

async function generateCoverLetterDraft() {
  const payload = {
    company_name: ($("cover-company")?.value || "").trim() || "Hiring Team",
    city: ($("cover-city")?.value || "").trim() || "Tamil Nadu",
    role: ($("cover-role")?.value || "").trim() || "Medical Coding Trainee",
    domain: $("cover-domain")?.value || "medical-coding",
  };
  try {
    const data = await apiJson("/api/cover-letter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if ($("cover-subject")) $("cover-subject").value = data.subject || "";
    if ($("cover-body")) $("cover-body").value = data.email_body || "";
    if ($("cover-short")) $("cover-short").value = data.short_message || "";
  } catch (err) {
    showToast(err.message);
  }
}

async function downloadCoverDocx({
  company_name,
  city,
  role,
  domain = "medical-coding",
  tailored_objective = "",
  tailored_bullets = [],
}) {
  try {
    const res = await fetch("/api/export/cover-docx", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_name,
        city,
        role,
        domain,
        tailored_objective,
        tailored_bullets,
      }),
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Cover_Letter_${company_name.replace(/[^a-z0-9]+/gi, "_")}.docx`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast("Downloaded tailored .docx cover letter");
  } catch (err) {
    showToast(err.message);
  }
}

function openApplicationDialog(existing = null, prefill = {}) {
  const form = $("app-form");
  if (!form) return;
  form.reset();
  if ($("app-dialog-title")) {
    $("app-dialog-title").textContent = existing ? "Edit Application" : "Log Job Application";
  }
  const src = existing || prefill;
  $("app-id").value = existing?.id || "";
  $("app-company").value = src.company_name || "";
  $("app-city").value = src.city || ($("city-input")?.value || "Chennai");
  $("app-role").value = src.role || "Medical Coding Trainee";
  $("app-status").value = src.status || "To Apply";
  $("app-applied-date").value = src.applied_date || "";
  $("app-followup-date").value = src.follow_up_date || "";
  $("app-url").value = src.apply_url || "";
  $("app-contact").value = src.contact_info || "";
  $("app-notes").value = src.notes || "";
  $("app-dialog")?.showModal();
}

function sendJobToAnalyzer(job) {
  if ($("an-title")) $("an-title").value = job.title || "Medical Coding Trainee";
  if ($("an-company")) $("an-company").value = job.company_name || "";
  if ($("an-city")) $("an-city").value = job.city || job.location || "Chennai";
  if ($("an-jd")) {
    const pieces = [job.summary || "", (job.matched_skills || []).join(", "), job.posted_date || ""];
    $("an-jd").value = pieces.filter(Boolean).join("\n");
  }
  switchView("analyzer", { focusHeading: true });
  runJobFitAnalysis();
}

function createJobCardElement(job) {
  const card = createEl("article", "job-card");

  const head = createEl("div", "job-card-head");
  const headText = createEl("div");
  headText.appendChild(createEl("h3", "job-card-title", job.title || "Open Position"));
  headText.appendChild(createEl("p", "job-card-company", job.company_name || "Tamil Nadu Employer"));
  head.append(headText, createEl("span", "score-pill", `${job.match_score ?? 0}%`));
  card.appendChild(head);

  const metaParts = [
    job.location || job.city || "Tamil Nadu",
    job.source_ats || "ATS Feed",
    job.posted_date || "Active",
  ].filter(Boolean);
  card.appendChild(createEl("p", "job-card-meta", metaParts.join(" · ")));

  const badges = createEl("div", "skill-chips");
  if (job.fresher_fit === "Fresher Eligible") {
    badges.appendChild(createEl("span", "badge badge-accent", "Fresher Eligible"));
  } else if (job.fresher_fit) {
    badges.appendChild(createEl("span", "badge", job.fresher_fit));
  }
  if (job.is_walkin) badges.appendChild(createEl("span", "badge badge-warn", "Walk-In / Drive"));
  (job.matched_skills || []).slice(0, 4).forEach((s) => {
    badges.appendChild(createEl("span", "skill-chip", s));
  });
  if (badges.childElementCount > 0) card.appendChild(badges);

  if (job.summary) card.appendChild(createEl("p", "rationale-text", job.summary));
  if (job.missing_skills?.length) {
    card.appendChild(createEl("p", "rationale-text", `Note: ${job.missing_skills.join(" · ")}`));
  }

  const actions = createEl("div", "job-card-actions");
  const applyLink = createExternalLink("Apply Exact Job ↗", job.apply_url, "btn btn-primary btn-sm");
  if (applyLink) actions.appendChild(applyLink);

  const analyzeBtn = createEl("button", "btn btn-secondary btn-sm", "Analyze Fit");
  analyzeBtn.type = "button";
  analyzeBtn.addEventListener("click", () => sendJobToAnalyzer(job));
  actions.appendChild(analyzeBtn);

  const trackBtn = createEl("button", "btn btn-ghost btn-sm", "+ Track");
  trackBtn.type = "button";
  trackBtn.addEventListener("click", () => {
    openApplicationDialog(null, {
      company_name: job.company_name,
      city: job.city || job.location,
      role: job.title,
      apply_url: job.apply_url,
      status: "To Apply",
      notes: `Source: ${job.source_ats || "ATS"}`,
    });
  });
  actions.appendChild(trackBtn);

  card.appendChild(actions);
  return card;
}

function renderJobsGrid() {
  const grid = $("jobs-grid");
  const statusEl = $("jobs-status-text");
  if (!grid) return;
  grid.replaceChildren();

  const count = state.jobs.length;
  if (statusEl) {
    const stamp = state.jobsUpdatedAt
      ? ` (Updated: ${state.jobsUpdatedAt.slice(0, 16).replace("T", " ")})`
      : "";
    statusEl.textContent = `${count} exact requisitions matched across Tamil Nadu${stamp}.`;
  }

  if (count === 0) {
    const empty = createEl("div", "result-card");
    empty.appendChild(
      createEl(
        "p",
        "section-sub",
        "No cached postings matched this filter yet. Click 'Refresh Live Jobs', click 'Reset', or open TN Company Directory -> Exact Jobs."
      )
    );
    grid.appendChild(empty);
    return;
  }

  state.jobs.forEach((job) => grid.appendChild(createJobCardElement(job)));
}

async function fetchJobs({ refresh = false } = {}) {
  const loading = $("jobs-loading");
  if (loading && refresh) loading.hidden = false;
  try {
    const params = buildFilterParams({ forJobs: true });
    if (refresh) params.set("refresh", "true");
    const data = await apiJson(`/api/jobs?${params.toString()}`);
    state.jobs = data.jobs || [];
    state.jobsUpdatedAt = data.updated_at || "";
    renderJobsGrid();
    syncNavBadges();
    if (refresh) showToast(`Refreshed ${state.jobs.length} live job postings`);
  } catch (err) {
    showToast(`Could not load live jobs: ${err.message}`);
  } finally {
    if (loading) loading.hidden = true;
  }
}

async function openCompanyJobsModal(company) {
  const dialog = $("company-jobs-dialog");
  if (!dialog) return;
  $("company-jobs-title").textContent = `${company.name} — Exact Open Jobs`;
  $("company-jobs-sub").textContent = `Fetching live postings & deep-filtered links for ${(company.cities || []).join(", ") || "Tamil Nadu"}.`;
  $("company-jobs-list").replaceChildren();
  $("company-deep-links").replaceChildren();
  $("company-jobs-loading").hidden = false;
  dialog.showModal();

  try {
    const vals = getFilterValues();
    const params = new URLSearchParams();
    if (vals.city) params.set("city", vals.city);
    if (vals.q) params.set("q", vals.q);
    const data = await apiJson(`/api/companies/${encodeURIComponent(company.id)}/jobs?${params.toString()}`);

    const listEl = $("company-jobs-list");
    listEl.replaceChildren();
    const jobs = data.jobs || [];
    if (jobs.length === 0) {
      listEl.appendChild(
        createEl(
          "p",
          "section-sub",
          "No public ATS JSON items were exposed directly right now. Use the Deep-Filtered Direct Links below to view live Tamil Nadu job listings on the company board and HR search."
        )
      );
    } else {
      jobs.forEach((job) => {
        listEl.appendChild(createJobCardElement({ ...job, company_name: company.name }));
      });
    }

    const linksBox = $("company-deep-links");
    linksBox.replaceChildren();
    const dlList = Array.isArray(data.deep_links) ? [...data.deep_links] : [];
    const hrUrl = company.job_portal_links?.hr_lookup;
    if (hrUrl) dlList.push({ label: "Find HR / Recruiters", url: hrUrl });
    dlList.forEach((item) => {
      const a = createExternalLink(`${item.label} ↗`, item.url, "btn btn-secondary btn-sm");
      if (a) linksBox.appendChild(a);
    });
  } catch (err) {
    $("company-jobs-list").appendChild(createEl("p", "error-msg", err.message));
  } finally {
    $("company-jobs-loading").hidden = true;
  }
}

/* ---------------- Directory Table & Invoker Command Sorting ---------------- */

function renderCompaniesTable() {
  const tbody = $("companies-tbody");
  const statusEl = $("directory-status-text");
  if (!tbody) return;
  tbody.replaceChildren();

  if (statusEl) {
    const cityLabel = ($("city-input")?.value || "").trim() || "All Tamil Nadu";
    statusEl.textContent = `${state.companies.length} employers matched for ${cityLabel}. Tap "Exact Jobs" to view direct postings or HR links.`;
  }

  if (state.companies.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 6;
    td.textContent = "No companies matched this filter. Click Reset or Web & Map Discovery.";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  state.companies.forEach((c) => {
    const tr = document.createElement("tr");
    tr.dataset.companyId = c.id;

    const th = document.createElement("th");
    th.scope = "row";
    th.dataset.sortValue = (c.name || "").toLowerCase();
    th.appendChild(createEl("span", "company-name-main", c.name));
    if (c.address_area) th.appendChild(createEl("span", "company-area", c.address_area));
    if (c.fresher_friendly) th.appendChild(createEl("span", "badge badge-accent", "Fresher Friendly"));
    tr.appendChild(th);

    const tdScore = document.createElement("td");
    tdScore.dataset.sortValue = String(c.match_score ?? 0);
    tdScore.appendChild(createEl("span", "score-pill", `${c.match_score ?? 0}%`));
    tr.appendChild(tdScore);

    const citiesStr = (c.cities || []).join(", ");
    const tdLoc = document.createElement("td");
    tdLoc.dataset.sortValue = citiesStr.toLowerCase();
    tdLoc.textContent = citiesStr || "Tamil Nadu";
    tr.appendChild(tdLoc);

    const tdDom = document.createElement("td");
    tdDom.dataset.sortValue = (c.domain_label || c.domain || "").toLowerCase();
    tdDom.textContent = c.domain_label || c.domain || "";
    tr.appendChild(tdDom);

    const tdRoles = document.createElement("td");
    const ul = createEl("ul", "role-list");
    (c.target_roles || []).slice(0, 3).forEach((role) => ul.appendChild(createEl("li", "", role)));
    tdRoles.appendChild(ul);
    if (c.match_reason) tdRoles.appendChild(createEl("p", "rationale-text", c.match_reason));
    tr.appendChild(tdRoles);

    const tdAct = document.createElement("td");
    const actBox = createEl("div", "cell-actions");

    const exactBtn = createEl("button", "btn btn-primary btn-sm", "Exact Jobs");
    exactBtn.type = "button";
    exactBtn.addEventListener("click", () => openCompanyJobsModal(c));
    actBox.appendChild(exactBtn);

    const directLink = createExternalLink("Direct Careers ↗", c.careers_url, "btn btn-secondary btn-sm");
    if (directLink) actBox.appendChild(directLink);

    const hrUrl = c.job_portal_links?.hr_lookup || c.hr_lookup_url;
    const hrLink = createExternalLink("HR Lookup ↗", hrUrl, "btn btn-ghost btn-sm");
    if (hrLink) actBox.appendChild(hrLink);

    const coverBtn = createEl("button", "btn btn-ghost btn-sm", "Cover Letter");
    coverBtn.type = "button";
    coverBtn.addEventListener("click", () => {
      openCoverLetterDialog({
        company_name: c.name,
        city: c.cities?.[0] || "Chennai",
        role: c.target_roles?.[0] || "Medical Coding Trainee",
        domain: c.domain || "medical-coding",
      });
    });
    actBox.appendChild(coverBtn);

    const trackBtn = createEl("button", "btn btn-ghost btn-sm", "+ Track");
    trackBtn.type = "button";
    trackBtn.addEventListener("click", () => {
      openApplicationDialog(null, {
        company_name: c.name,
        city: c.cities?.[0] || "Chennai",
        role: c.target_roles?.[0] || "Medical Coding Trainee",
        apply_url: c.careers_url || "",
        status: "To Apply",
      });
    });
    actBox.appendChild(trackBtn);

    if (c.source === "custom" || String(c.id || "").startsWith("custom-")) {
      const delBtn = createEl("button", "btn btn-danger btn-sm", "Remove");
      delBtn.type = "button";
      delBtn.addEventListener("click", () => deleteCustomCompany(c.id));
      actBox.appendChild(delBtn);
    }

    tdAct.appendChild(actBox);
    tr.appendChild(tdAct);
    tbody.appendChild(tr);
  });
}

function initSortableDirectoryTable() {
  const table = $("companies-table");
  const tbody = $("companies-tbody");
  if (!table || !tbody) return;

  const sortByHeader = (headerTh) => {
    const colIndex = Array.from(headerTh.parentElement.children).indexOf(headerTh);
    const type = headerTh.dataset.type || "text";
    const current = headerTh.getAttribute("aria-sort");
    const nextDir = current === "ascending" ? "descending" : "ascending";

    headerTh.parentElement.querySelectorAll("th[aria-sort]").forEach((th) => {
      if (th !== headerTh) th.removeAttribute("aria-sort");
    });
    headerTh.setAttribute("aria-sort", nextDir);

    const rows = Array.from(tbody.querySelectorAll("tr"));
    rows.sort((a, b) => {
      const cellA = a.children[colIndex];
      const cellB = b.children[colIndex];
      const valA = cellA?.dataset.sortValue ?? cellA?.textContent.trim() ?? "";
      const valB = cellB?.dataset.sortValue ?? cellB?.textContent.trim() ?? "";
      let cmp = 0;
      if (type === "number") cmp = (parseFloat(valA) || 0) - (parseFloat(valB) || 0);
      else cmp = valA.localeCompare(valB);
      return nextDir === "ascending" ? cmp : -cmp;
    });

    const moveRows = () => rows.forEach((tr) => tbody.appendChild(tr));
    if (document.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      document.startViewTransition(moveRows);
    } else {
      moveRows();
    }
  };

  table.addEventListener("command", (e) => {
    if (e.command !== "--sort") return;
    const th = e.source?.closest("th");
    if (th) sortByHeader(th);
  });

  if (!("commandForElement" in HTMLButtonElement.prototype)) {
    table.querySelectorAll('thead button[command="--sort"]').forEach((btn) => {
      btn.addEventListener("click", () => {
        const th = btn.closest("th");
        if (th) sortByHeader(th);
      });
    });
  }
}

async function fetchCompanies() {
  try {
    const params = buildFilterParams({ forJobs: false });
    const data = await apiJson(`/api/companies?${params.toString()}`);
    state.companies = data.companies || [];
    state.portalShortcuts = data.portal_shortcuts || {};
    renderPortalShortcuts();
    renderCompaniesTable();
    syncExportLinks();
    syncNavBadges();
  } catch (err) {
    showToast(`Failed to load companies: ${err.message}`);
  }
}

async function deleteCustomCompany(companyId) {
  try {
    await apiJson(`/api/companies/custom/${encodeURIComponent(companyId)}`, { method: "DELETE" });
    const customList = readStorage(STORAGE_CUSTOM, []).filter((item) => item.id !== companyId);
    writeStorage(STORAGE_CUSTOM, customList);
    await fetchCompanies();
    showToast("Removed custom company");
  } catch (err) {
    showToast(err.message);
  }
}

/* ---------------- Live Web & OSM Discovery ---------------- */

function buildDiscoveryCard(item, { isOsm = false } = {}) {
  const card = createEl("article", "result-card");
  const title = item.name || item.title || (isOsm ? "Healthcare Facility" : "Web Result");
  const targetUrl = item.careers_url || item.website || item.url || "";
  const cityLabel = (Array.isArray(item.cities) && item.cities[0]) || item.city || "Tamil Nadu";
  const top = createEl("div", "result-card-top");
  top.appendChild(createEl("h4", "result-card-title", title));
  if (item.match_score !== undefined) {
    top.appendChild(createEl("span", "score-pill", `${item.match_score}%`));
  }
  card.appendChild(top);

  const metaParts = [
    cityLabel,
    item.domain_label || item.source || (isOsm ? "OpenStreetMap" : "Web Search"),
  ].filter(Boolean);
  card.appendChild(createEl("p", "result-card-meta", metaParts.join(" · ")));

  const desc = item.notes || item.snippet || item.address_area || "";
  if (desc) card.appendChild(createEl("p", "rationale-text", desc));

  const row = createEl("div", "job-card-actions");
  const openLink = createExternalLink(isOsm ? "Website / Search ↗" : "Open Page ↗", targetUrl, "btn btn-primary btn-sm");
  if (openLink) row.appendChild(openLink);

  const osmUrl =
    item.osm_url ||
    (item.lat && item.lon ? `https://www.openstreetmap.org/?mlat=${item.lat}&mlon=${item.lon}#map=16/${item.lat}/${item.lon}` : "");
  const mapLink = createExternalLink("View Map ↗", osmUrl, "btn btn-secondary btn-sm");
  if (mapLink) row.appendChild(mapLink);

  const saveBtn = createEl("button", "btn btn-ghost btn-sm", "+ Save Company");
  saveBtn.type = "button";
  saveBtn.addEventListener("click", () => {
    $("comp-name").value = title.split("-")[0].trim().slice(0, 60);
    $("comp-careers").value = safeHttpUrl(targetUrl) || "";
    $("comp-cities").value = cityLabel || ($("city-input")?.value || "Salem").trim();
    $("company-dialog")?.showModal();
  });
  row.appendChild(saveBtn);

  card.appendChild(row);
  return card;
}

function renderDiscoveryResults() {
  const webBox = $("web-results-list");
  const osmBox = $("osm-results-list");
  if (!webBox || !osmBox) return;

  webBox.replaceChildren();
  const webItems = state.discovery.web_results || [];
  if (webItems.length === 0) {
    webBox.appendChild(createEl("p", "section-sub", "Click 'Run Live Discovery' to fetch live TN career pages & job boards."));
  } else {
    webItems.forEach((item) => webBox.appendChild(buildDiscoveryCard(item)));
  }

  osmBox.replaceChildren();
  const osmItems = state.discovery.osm_results || [];
  if (osmItems.length === 0) {
    osmBox.appendChild(createEl("p", "section-sub", "OpenStreetMap TN hospital/pharma facilities will appear here."));
  } else {
    osmItems.forEach((item) => osmBox.appendChild(buildDiscoveryCard(item, { isOsm: true })));
  }
}

async function runLiveDiscovery() {
  switchView("discovery", { focusHeading: true });
  const loading = $("discovery-loading");
  if (loading) loading.hidden = false;
  try {
    const vals = getFilterValues();
    const params = new URLSearchParams({
      city: vals.city || "Salem",
      domain: vals.domain || "all",
      q: vals.q || "",
      include_osm: "true",
    });
    const data = await apiJson(`/api/discover?${params.toString()}`);
    state.discovery = {
      web_results: data.web_results || [],
      osm_results: data.osm_results || [],
    };
    if ($("discovery-status-text") && data.source_note) {
      $("discovery-status-text").textContent = data.source_note;
    }
    renderDiscoveryResults();
    syncNavBadges();
    showToast(`Found ${state.discovery.web_results.length} web & ${state.discovery.osm_results.length} map results`);
  } catch (err) {
    showToast(`Discovery failed: ${err.message}`);
  } finally {
    if (loading) loading.hidden = true;
  }
}

/* ---------------- Phase 1 & 2: Job Fit Analyzer ---------------- */

async function runJobFitAnalysis() {
  const payload = {
    title: ($("an-title")?.value || "").trim() || "Medical Coding Trainee",
    company_name: ($("an-company")?.value || "").trim() || "Target Employer",
    city: ($("an-city")?.value || "").trim() || "Tamil Nadu",
    jd_text: ($("an-jd")?.value || "").trim(),
  };

  try {
    const res = await apiJson("/api/assistant/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.lastFitAnalysis = { ...payload, result: res };
    renderFitAnalysis(res, payload);
    showToast(`Fit Score: ${res.fit_score}% (${res.verdict})`);
  } catch (err) {
    showToast(err.message);
  }
}

function renderFitAnalysis(res, payload) {
  const out = $("analyzer-result");
  if (!out) return;
  out.replaceChildren();
  out.hidden = false;

  const summaryCard = createEl("article", "analyzer-card");
  const head = createEl("div", "job-card-head");
  const titleWrap = createEl("div");
  titleWrap.appendChild(createEl("h3", "sub-heading", `${payload.title} @ ${payload.company_name}`));
  titleWrap.appendChild(createEl("p", "job-card-meta", `${res.verdict || ""} · City: ${payload.city}`));
  head.append(titleWrap, createEl("span", "score-pill", `${res.fit_score ?? 0}%`));
  summaryCard.appendChild(head);

  if (res.matched_skills?.length) {
    summaryCard.appendChild(createEl("p", "job-card-meta", "Matched Skills:"));
    const chips = createEl("div", "skill-chips");
    res.matched_skills.forEach((s) => chips.appendChild(createEl("span", "badge badge-accent", s)));
    summaryCard.appendChild(chips);
  }

  if (res.missing_or_preferred?.length) {
    summaryCard.appendChild(createEl("p", "job-card-meta", "Preferred Keywords / Focus Areas:"));
    const chips = createEl("div", "skill-chips");
    res.missing_or_preferred.forEach((s) => chips.appendChild(createEl("span", "badge badge-warn", s)));
    summaryCard.appendChild(chips);
  }
  out.appendChild(summaryCard);

  const resumeCard = createEl("article", "analyzer-card");
  resumeCard.appendChild(createEl("h3", "sub-heading", "Tailored Resume Objective & Bullets"));
  resumeCard.appendChild(createEl("p", "", res.tailored_objective || ""));
  const ul = createEl("ul", "role-list");
  (res.tailored_bullets || []).forEach((b) => ul.appendChild(createEl("li", "", b)));
  resumeCard.appendChild(ul);

  if (res.prep_tips?.length) {
    resumeCard.appendChild(createEl("h4", "sub-heading", "Focus Areas Before Interview"));
    const tipsUl = createEl("ul", "role-list");
    res.prep_tips.forEach((t) => tipsUl.appendChild(createEl("li", "", t)));
    resumeCard.appendChild(tipsUl);
  }

  const actions = createEl("div", "dialog-inline-actions");
  const docxBtn = createEl("button", "btn btn-primary btn-sm", "Download Tailored Cover Letter (.docx)");
  docxBtn.type = "button";
  docxBtn.addEventListener("click", () => {
    downloadCoverDocx({
      company_name: payload.company_name,
      city: payload.city,
      role: payload.title,
      domain: res.domain || "medical-coding",
      tailored_objective: res.tailored_objective || "",
      tailored_bullets: res.tailored_bullets || [],
    });
  });
  actions.appendChild(docxBtn);

  const trackBtn = createEl("button", "btn btn-secondary btn-sm", "Log to Application Tracker");
  trackBtn.type = "button";
  trackBtn.addEventListener("click", () => {
    openApplicationDialog(null, {
      company_name: payload.company_name,
      city: payload.city,
      role: payload.title,
      status: "To Apply",
      notes: `Analyzed Fit: ${res.fit_score}%`,
    });
  });
  actions.appendChild(trackBtn);
  resumeCard.appendChild(actions);

  out.appendChild(resumeCard);
}

/* ---------------- Application Tracker & Cloud/Local Sync ---------------- */

function renderTrackerTable() {
  const tbody = $("tracker-tbody");
  const summaryBox = $("tracker-status-summary");
  if (!tbody) return;

  if (summaryBox) {
    summaryBox.replaceChildren();
    const counts = {};
    state.statusOptions.forEach((s) => (counts[s] = 0));
    state.applications.forEach((a) => {
      counts[a.status] = (counts[a.status] || 0) + 1;
    });
    state.statusOptions.forEach((s) => {
      summaryBox.appendChild(createEl("span", "skill-chip", `${s}: ${counts[s] || 0}`));
    });
  }

  tbody.replaceChildren();
  if (state.applications.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 7;
    td.textContent = "No applications logged yet. Tap '+ Track' on any open job or '+ Log Application'.";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  state.applications.forEach((app) => {
    const tr = document.createElement("tr");

    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = app.company_name || "Company";
    tr.appendChild(th);

    tr.appendChild(createEl("td", "", app.city || ""));
    tr.appendChild(createEl("td", "", app.role || ""));

    const tdStatus = document.createElement("td");
    const sel = createEl("select", "tracker-status-select");
    sel.setAttribute("aria-label", `Status for ${app.company_name}`);
    state.statusOptions.forEach((st) => {
      const opt = createEl("option", "", st);
      opt.value = st;
      if (st === app.status) opt.selected = true;
      sel.appendChild(opt);
    });
    sel.addEventListener("change", async () => {
      try {
        const updated = await apiJson(`/api/applications/${encodeURIComponent(app.id)}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: sel.value }),
        });
        const idx = state.applications.findIndex((item) => item.id === app.id);
        if (idx >= 0) state.applications[idx] = updated;
        writeStorage(STORAGE_APPS, state.applications);
        await fetchPrepAndAlerts();
        renderTrackerTable();
        showToast(`Status updated to ${sel.value}`);
      } catch (err) {
        showToast(err.message);
      }
    });
    tdStatus.appendChild(sel);
    tr.appendChild(tdStatus);

    const datesText = [
      app.applied_date ? `Applied: ${app.applied_date}` : "",
      app.follow_up_date ? `Follow-up: ${app.follow_up_date}` : "",
    ]
      .filter(Boolean)
      .join(" | ");
    tr.appendChild(createEl("td", "", datesText || "—"));

    const contactText = [app.contact_info, app.notes].filter(Boolean).join(" — ");
    tr.appendChild(createEl("td", "", contactText || "—"));

    const tdAct = document.createElement("td");
    const actBox = createEl("div", "cell-actions");
    const openLink = createExternalLink("Open ↗", app.apply_url, "btn btn-ghost btn-sm");
    if (openLink) actBox.appendChild(openLink);

    const editBtn = createEl("button", "btn btn-secondary btn-sm", "Edit");
    editBtn.type = "button";
    editBtn.addEventListener("click", () => openApplicationDialog(app));
    actBox.appendChild(editBtn);

    const delBtn = createEl("button", "btn btn-danger btn-sm", "Delete");
    delBtn.type = "button";
    delBtn.addEventListener("click", () => deleteApplication(app.id));
    actBox.appendChild(delBtn);

    tdAct.appendChild(actBox);
    tr.appendChild(tdAct);
    tbody.appendChild(tr);
  });
}

async function deleteApplication(appId) {
  try {
    await apiJson(`/api/applications/${encodeURIComponent(appId)}`, { method: "DELETE" });
    state.applications = state.applications.filter((a) => a.id !== appId);
    writeStorage(STORAGE_APPS, state.applications);
    renderTrackerTable();
    await fetchPrepAndAlerts();
    showToast("Application deleted");
  } catch (err) {
    showToast(err.message);
  }
}

/* ---------------- Interview Prep & Follow-Up Alerts ---------------- */

function renderPrepAndAlerts() {
  const alertsBox = $("followups-list");
  if (alertsBox) {
    alertsBox.replaceChildren();
    if (state.followupAlerts.length === 0) {
      alertsBox.appendChild(
        createEl(
          "p",
          "section-sub",
          "No urgent follow-ups right now. Applications marked 'Applied' for 5+ days automatically trigger reminders here."
        )
      );
    } else {
      state.followupAlerts.forEach((alert) => {
        const card = createEl("article", "result-card");
        const top = createEl("div", "result-card-top");
        top.appendChild(createEl("h4", "result-card-title", `${alert.company_name} — ${alert.role || ""}`));
        top.appendChild(createEl("span", "badge badge-warn", alert.status || "Follow-Up Due"));
        card.appendChild(top);
        card.appendChild(createEl("p", "result-card-meta", `${alert.city || "Tamil Nadu"} · ${alert.due_reason || "Follow-up due"}`));
        const row = createEl("div", "job-card-actions");
        if (alert.followup_email) {
          const copyBtn = createEl("button", "btn btn-secondary btn-sm", "Copy Follow-Up Email");
          copyBtn.type = "button";
          copyBtn.addEventListener("click", async () => {
            try {
              await navigator.clipboard.writeText(alert.followup_email);
              showToast(`Copied follow-up email for ${alert.company_name}`);
            } catch {
              showToast("Ask B.Pharm AI Copilot to customize this draft");
            }
          });
          row.appendChild(copyBtn);
        }
        const copilotBtn = createEl("button", "btn btn-primary btn-sm", "Ask AI to Draft Follow-Up");
        copilotBtn.type = "button";
        copilotBtn.addEventListener("click", () => {
          switchView("copilot", { focusHeading: true });
          sendCopilotMessage(
            `Draft a polite follow-up email for ${alert.company_name} regarding my ${alert.role || "B.Pharm trainee"} application (${alert.city || "Tamil Nadu"}).`
          );
        });
        row.appendChild(copilotBtn);
        card.appendChild(row);
        alertsBox.appendChild(card);
      });
    }
  }

  const qBox = $("prep-questions-list");
  if (qBox) {
    qBox.replaceChildren();
    const groups = Array.isArray(state.interviewBank)
      ? [["Interview Topics", state.interviewBank]]
      : Object.entries(state.interviewBank || {});
    groups.forEach(([topicKey, items]) => {
      if (!Array.isArray(items) || items.length === 0) return;
      qBox.appendChild(createEl("h4", "sub-heading", topicKey.replace(/-/g, " ").toUpperCase()));
      items.forEach((item) => {
        const det = createEl("details", "prep-item");
        det.appendChild(createEl("summary", "", item.question || item.q || "Question"));
        det.appendChild(createEl("p", "rationale-text", item.answer || item.a || ""));
        if (item.tip) {
          const tipP = createEl("p", "job-card-meta");
          tipP.append(createEl("strong", "", "Pro Tip: "), document.createTextNode(item.tip));
          det.appendChild(tipP);
        }
        qBox.appendChild(det);
      });
    });
  }
}

async function fetchPrepAndAlerts() {
  try {
    const topic = $("prep-domain-select")?.value || "all";
    const data = await apiJson(`/api/assistant/prep?domain=${encodeURIComponent(topic)}`);
    state.followupAlerts = data.followup_alerts || [];
    state.interviewBank = data.interview_bank || {};
    renderPrepAndAlerts();
    syncNavBadges();
  } catch (err) {
    showToast(err.message);
  }
}

/* ---------------- B.Pharm AI Career Copilot (Safe Formatted Rendering) ---------------- */

function renderSafeFormattedLines(container, text) {
  const lines = String(text || "").split(/\r?\n/);
  let currentList = null;
  let currentListTag = "";

  const appendFormattedText = (parent, lineText) => {
    const parts = lineText.split(/(\*\*[^*]+\*\*)/g);
    parts.forEach((part) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        parent.appendChild(createEl("strong", "", part.slice(2, -2)));
      } else if (part) {
        parent.appendChild(document.createTextNode(part));
      }
    });
  };

  lines.forEach((raw) => {
    const trimmed = raw.trim();
    if (!trimmed) {
      currentList = null;
      currentListTag = "";
      return;
    }
    const isBullet = trimmed.startsWith("- ") || trimmed.startsWith("* ");
    const ordMatch = trimmed.match(/^(\d+)\.\s+/);
    if (isBullet || ordMatch) {
      const targetTag = ordMatch ? "ol" : "ul";
      if (!currentList || currentListTag !== targetTag) {
        currentList = document.createElement(targetTag);
        currentListTag = targetTag;
        container.appendChild(currentList);
      }
      const li = document.createElement("li");
      if (ordMatch) {
        li.value = Number(ordMatch[1]);
      }
      const cleanItem = trimmed.replace(/^([-*]|\d+\.)\s+/, "");
      appendFormattedText(li, cleanItem);
      currentList.appendChild(li);
    } else {
      currentList = null;
      currentListTag = "";
      const p = document.createElement("p");
      appendFormattedText(p, trimmed.replace(/^#+\s*/, ""));
      container.appendChild(p);
    }
  });
}

function appendChatBubble(text, { isUser = false, modeLabel = "" } = {}) {
  const log = $("copilot-log");
  if (!log) return;
  const msg = createEl("div", isUser ? "chat-msg chat-user" : "chat-msg");
  if (isUser) {
    msg.appendChild(createEl("p", "", text));
  } else {
    renderSafeFormattedLines(msg, text);
    if (modeLabel) {
      msg.appendChild(createEl("span", "chat-mode-tag", modeLabel));
    }
  }
  log.appendChild(msg);
  log.scrollTop = log.scrollHeight;
}

function resetCopilotChat() {
  state.copilotHistory = [];
  const log = $("copilot-log");
  if (!log) return;
  log.replaceChildren();
  appendChatBubble(
    "Welcome to your B.Pharm & Tamil Nadu Healthcare Career Copilot! Pick a B.Pharm track above or ask anything about Medical Coding (ICD-10/CPT/HCPCS), Pharmacovigilance (ICSR/MedDRA/Argus), Pharma QA/QC (GMP/ALCOA+/HPLC), Hospital Pharmacy, or Tamil Nadu employers.",
    { modeLabel: state.geminiConfigured ? "Gemini AI Ready" : "Built-In B.Pharm Coach" }
  );
}

async function sendCopilotMessage(promptText) {
  const clean = promptText.trim();
  if (!clean) return;
  appendChatBubble(clean, { isUser: true });

  const keyInput = $("gemini-key-input");
  const apiKey = (keyInput?.value || "").trim();
  if (apiKey) {
    try {
      sessionStorage.setItem(SESSION_GEMINI_KEY, apiKey);
    } catch {
      // Ignore
    }
  }

  const sendBtn = $("copilot-send-btn");
  if (sendBtn) sendBtn.disabled = true;

  const headers = { "Content-Type": "application/json" };
  if (apiKey) headers["X-Gemini-Api-Key"] = apiKey;

  const focusArea = $("copilot-focus-select")?.value || "all";
  const historySnapshot = state.copilotHistory.slice(-6);
  state.copilotHistory.push({ role: "user", text: clean });

  try {
    const vals = getFilterValues();
    const res = await apiJson("/api/assistant/chat", {
      method: "POST",
      headers,
      body: JSON.stringify({
        message: clean,
        city: vals.city || "",
        domain: vals.domain || "all",
        focus_area: focusArea,
        history: historySnapshot,
      }),
    });
    const reply = res.reply || "Ready to help!";
    state.copilotHistory.push({ role: "model", text: reply });
    const modeLabel = String(res.mode || "").startsWith("gemini")
      ? `Answered via Gemini (${res.mode.split(":")[1] || "AI"})`
      : res.fallback_reason
      ? `Built-In B.Pharm Assistant (Gemini note: ${res.fallback_reason})`
      : "Built-In B.Pharm Assistant";
    appendChatBubble(reply, { modeLabel });
  } catch (err) {
    appendChatBubble(`Could not reach copilot: ${err.message}`);
  } finally {
    if (sendBtn) sendBtn.disabled = false;
  }
}

function initCopilot() {
  const savedKey = (() => {
    try {
      return sessionStorage.getItem(SESSION_GEMINI_KEY) || "";
    } catch {
      return "";
    }
  })();
  if (savedKey && $("gemini-key-input")) {
    $("gemini-key-input").value = savedKey;
  }

  $("gemini-key-input")?.addEventListener("input", updateGeminiStatusUI);

  $("open-copilot-btn")?.addEventListener("click", () => {
    switchView("copilot", { focusHeading: false });
    $("copilot-input")?.focus();
  });

  $("copilot-clear-btn")?.addEventListener("click", () => {
    resetCopilotChat();
    showToast("Started a fresh B.Pharm Copilot conversation");
  });

  document.querySelectorAll(".copilot-prompt-btn[data-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.track && $("copilot-focus-select")) {
        $("copilot-focus-select").value = btn.dataset.track;
      }
      if (btn.dataset.prompt) sendCopilotMessage(btn.dataset.prompt);
    });
  });

  const input = $("copilot-input");
  input?.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
  });

  $("copilot-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = input?.value || "";
    if (!text.trim()) return;
    input.value = "";
    sendCopilotMessage(text);
  });
}

/* ---------------- Forms, Validation & Modals ---------------- */

function initDialogLightDismissAndValidation() {
  document.querySelectorAll("dialog:not(.Drawer)").forEach((dialog) => {
    dialog.addEventListener("close", () => {
      dialog.returnValue = "";
    });

    if (!("closedBy" in dialog)) {
      dialog.addEventListener("click", (e) => {
        if (!dialog.open) return;
        const rect = dialog.getBoundingClientRect();
        const inDialog =
          rect.top <= e.clientY &&
          e.clientY <= rect.top + rect.height &&
          rect.left <= e.clientX &&
          e.clientX <= rect.left + rect.width;
        if (!inDialog) dialog.close();
      });
    }
  });

  document.addEventListener(
    "blur",
    (e) => {
      const target = e.target;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLSelectElement ||
        target instanceof HTMLTextAreaElement
      ) {
        if (target.hasAttribute("required") || target.type === "url") {
          target.classList.toggle("user-invalid-fallback", !target.validity.valid);
        }
      }
    },
    true
  );
}

function initFormsAndActions() {
  // Quick B.Pharm track chips
  document.querySelectorAll(".track-chip-btn[data-domain]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if ($("domain-select")) $("domain-select").value = btn.dataset.domain || "all";
      if ($("keyword-input")) $("keyword-input").value = btn.dataset.q || "";
      updateTrackButtonPressed();
      updateFilterSummaryBadge();
      if (state.activeView !== "jobs" && state.activeView !== "directory") {
        switchView("jobs");
      }
      await Promise.all([fetchJobs({ refresh: false }), fetchCompanies()]);
    });
  });

  // Global filter form — explicit Apply Filter submit only (no auto-submit on select/checkbox change)
  $("filter-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    updateHubButtonPressed();
    updateTrackButtonPressed();
    await Promise.all([fetchJobs({ refresh: false }), fetchCompanies()]);
    announce("Updated job postings and TN company directory");
  });

  $("reset-filters-btn")?.addEventListener("click", async () => {
    if ($("city-input")) $("city-input").value = "";
    if ($("domain-select")) $("domain-select").value = "all";
    if ($("keyword-input")) $("keyword-input").value = "";
    if ($("nearby-checkbox")) $("nearby-checkbox").checked = true;
    if ($("fresher-checkbox")) $("fresher-checkbox").checked = false;
    if ($("walkin-checkbox")) $("walkin-checkbox").checked = false;
    updateHubButtonPressed();
    updateTrackButtonPressed();
    await Promise.all([fetchJobs({ refresh: false }), fetchCompanies()]);
    showToast("Filters reset to All Tamil Nadu");
  });

  document.querySelectorAll(".chip-btn[data-city]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if ($("city-input")) $("city-input").value = btn.dataset.city || "";
      updateHubButtonPressed();
      await Promise.all([fetchJobs({ refresh: false }), fetchCompanies()]);
    });
  });

  $("live-discover-btn")?.addEventListener("click", runLiveDiscovery);
  $("panel-discover-trigger")?.addEventListener("click", runLiveDiscovery);
  $("refresh-live-jobs-btn")?.addEventListener("click", () => fetchJobs({ refresh: true }));

  $("analyzer-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    runJobFitAnalysis();
  });

  $("an-download-docx-btn")?.addEventListener("click", () => {
    const company_name = ($("an-company")?.value || "").trim() || "Target Company";
    const city = ($("an-city")?.value || "").trim() || "Tamil Nadu";
    const role = ($("an-title")?.value || "").trim() || "Medical Coding Trainee";
    const r = state.lastFitAnalysis?.result || {};
    downloadCoverDocx({
      company_name,
      city,
      role,
      domain: r.domain || "medical-coding",
      tailored_objective: r.tailored_objective || "",
      tailored_bullets: r.tailored_bullets || [],
    });
  });

  $("cover-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    generateCoverLetterDraft();
  });

  $("cover-docx-btn")?.addEventListener("click", () => {
    downloadCoverDocx({
      company_name: ($("cover-company")?.value || "").trim() || "Hiring Team",
      city: ($("cover-city")?.value || "").trim() || "Tamil Nadu",
      role: ($("cover-role")?.value || "").trim() || "Medical Coding Trainee",
      domain: $("cover-domain")?.value || "medical-coding",
    });
  });

  $("cover-track-btn")?.addEventListener("click", () => {
    const company_name = $("cover-company")?.value || "";
    const city = $("cover-city")?.value || "";
    const role = $("cover-role")?.value || "";
    $("cover-dialog")?.close();
    openApplicationDialog(null, { company_name, city, role, status: "To Apply" });
  });

  document.querySelectorAll("[data-copy-target]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = $(btn.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.value || "");
        showToast("Copied to clipboard");
      } catch {
        showToast("Select and copy text manually");
      }
    });
  });

  $("open-add-company-btn")?.addEventListener("click", () => {
    $("company-form")?.reset();
    $("company-dialog")?.showModal();
  });

  $("company-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      name: String(fd.get("name") || "").trim(),
      domain: String(fd.get("domain") || "medical-coding"),
      cities: String(fd.get("cities") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      careers_url: String(fd.get("careers_url") || "").trim(),
      website: String(fd.get("website") || "").trim(),
      target_roles: String(fd.get("target_roles") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      notes: String(fd.get("notes") || "").trim(),
      fresher_friendly: Boolean(fd.get("fresher_friendly")),
    };
    try {
      const created = await apiJson("/api/companies/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const customList = readStorage(STORAGE_CUSTOM, []);
      customList.push(created);
      writeStorage(STORAGE_CUSTOM, customList);
      $("company-dialog")?.close();
      await fetchCompanies();
      showToast(`Added ${created.name} to directory`);
    } catch (err) {
      showToast(err.message);
    }
  });

  $("new-app-btn")?.addEventListener("click", () => openApplicationDialog(null));

  $("app-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = ($("app-id")?.value || "").trim();
    const payload = {
      company_name: ($("app-company")?.value || "").trim(),
      city: ($("app-city")?.value || "").trim(),
      role: ($("app-role")?.value || "").trim(),
      status: $("app-status")?.value || "To Apply",
      applied_date: $("app-applied-date")?.value || "",
      follow_up_date: $("app-followup-date")?.value || "",
      apply_url: ($("app-url")?.value || "").trim(),
      contact_info: ($("app-contact")?.value || "").trim(),
      notes: ($("app-notes")?.value || "").trim(),
    };
    try {
      if (id) {
        const updated = await apiJson(`/api/applications/${encodeURIComponent(id)}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const idx = state.applications.findIndex((item) => item.id === id);
        if (idx >= 0) state.applications[idx] = updated;
        showToast(`Updated ${updated.company_name}`);
      } else {
        const created = await apiJson("/api/applications", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        state.applications.unshift(created);
        showToast(`Tracked ${created.company_name}`);
      }
      writeStorage(STORAGE_APPS, state.applications);
      $("app-dialog")?.close();
      renderTrackerTable();
      await fetchPrepAndAlerts();
    } catch (err) {
      showToast(err.message);
    }
  });

  $("backup-json-btn")?.addEventListener("click", () => {
    const bundle = {
      exported_at: new Date().toISOString(),
      applications: state.applications,
      custom_companies: readStorage(STORAGE_CUSTOM, []),
      profile: state.profile,
    };
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "tn_job_tracker_backup.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast("Downloaded tracker backup JSON");
  });

  $("restore-json-btn")?.addEventListener("click", () => {
    $("restore-json-input")?.click();
  });

  $("restore-json-input")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const synced = await apiJson("/api/tracker/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          applications: parsed.applications || [],
          custom_companies: parsed.custom_companies || [],
          profile: parsed.profile || null,
          force_profile: Boolean(parsed.profile),
        }),
      });
      state.applications = synced.applications || [];
      if (synced.profile) state.profile = synced.profile;
      writeStorage(STORAGE_APPS, state.applications);
      writeStorage(STORAGE_CUSTOM, synced.custom_companies || []);
      if (synced.profile) writeStorage(STORAGE_PROFILE, { ...synced.profile, user_uploaded: true });
      renderProfile();
      renderTrackerTable();
      await Promise.all([fetchCompanies(), fetchJobs(), fetchPrepAndAlerts()]);
      showToast("Tracker backup restored");
    } catch (err) {
      showToast(`Restore failed: ${err.message}`);
    } finally {
      e.target.value = "";
    }
  });

  $("sidebar-resume-btn")?.addEventListener("click", () => {
    renderProfile();
    $("resume-dialog")?.showModal();
  });

  $("resume-upload-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const file = $("resume-file-input")?.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const profile = await apiJson("/api/resume/upload", { method: "POST", body: fd });
      state.profile = profile;
      writeStorage(STORAGE_PROFILE, { ...profile, user_uploaded: true });
      renderProfile();
      $("resume-dialog")?.close();
      await Promise.all([fetchJobs(), fetchCompanies()]);
      showToast(`Updated profile for ${profile.name} & re-scored jobs`);
    } catch (err) {
      showToast(err.message);
    }
  });

  $("reset-resume-btn")?.addEventListener("click", async () => {
    try {
      localStorage.removeItem(STORAGE_PROFILE);
      const profile = await apiJson("/api/profile/reset", { method: "POST" });
      state.profile = profile;
      renderProfile();
      $("resume-dialog")?.close();
      await Promise.all([fetchJobs(), fetchCompanies()]);
      showToast("Reset to default candidate profile");
    } catch (err) {
      showToast(err.message);
    }
  });

  $("prep-domain-select")?.addEventListener("change", fetchPrepAndAlerts);
}

/* ---------------- Boot Sequence ---------------- */

async function syncLocalWithServer() {
  const localApps = readStorage(STORAGE_APPS, []);
  const localCustom = readStorage(STORAGE_CUSTOM, []);
  const localProfile = readStorage(STORAGE_PROFILE, null);
  try {
    const synced = await apiJson("/api/tracker/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        applications: localApps,
        custom_companies: localCustom,
        profile: localProfile?.user_uploaded ? localProfile : null,
        force_profile: Boolean(localProfile?.user_uploaded),
      }),
    });
    state.applications = synced.applications || [];
    state.profile = synced.profile || (await apiJson("/api/profile"));
    writeStorage(STORAGE_APPS, state.applications);
    writeStorage(STORAGE_CUSTOM, synced.custom_companies || []);
  } catch {
    state.profile = await apiJson("/api/profile");
    const appsRes = await apiJson("/api/applications");
    state.applications = appsRes.applications || [];
  }
}

async function boot() {
  initThemeStudio();
  initNavigationAndDrawer();
  initSortableDirectoryTable();
  initCopilot();
  initDialogLightDismissAndValidation();
  initFormsAndActions();

  try {
    state.meta = await apiJson("/api/meta");
    state.geminiConfigured = Boolean(state.meta.gemini_configured);
    if (Array.isArray(state.meta.statuses)) {
      state.statusOptions = state.meta.statuses;
    }
    renderMetaDatalist();
  } catch (err) {
    showToast(`Failed to load metadata: ${err.message}`);
  }

  updateGeminiStatusUI();
  resetCopilotChat();

  await syncLocalWithServer();
  renderProfile();
  renderTrackerTable();
  renderDiscoveryResults();
  updateHubButtonPressed();
  updateTrackButtonPressed();

  await Promise.all([fetchJobs({ refresh: false }), fetchCompanies(), fetchPrepAndAlerts()]);
  switchView("jobs");
}

document.addEventListener("DOMContentLoaded", boot);

(() => {
  "use strict";

  const STORAGE_KEYS = {
    apps: "tnjf_applications_v1",
    customCompanies: "tnjf_custom_companies_v1",
    profile: "tnjf_profile_v1",
  };

  function readStorage(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function writeStorage(key, value) {
    try {
      if (value === null || value === undefined) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(value));
    } catch (_) {}
  }

  function syncLocalCustomCompanies() {
    const customs = state.companies.filter((c) => c.source === "custom");
    if (customs.length || readStorage(STORAGE_KEYS.customCompanies, []).length) {
      writeStorage(STORAGE_KEYS.customCompanies, customs);
    }
  }

  const state = {
    meta: null,
    profile: null,
    companies: [],
    portalShortcuts: {},
    discovery: { web_results: [], osm_results: [] },
    applications: [],
    toastTimer: null,
  };

  const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

  function el(tag, props = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "className") node.className = v;
      else if (k === "textContent") node.textContent = v;
      else if (k.startsWith("data-")) node.setAttribute(k, v);
      else if (v !== undefined && v !== null) node.setAttribute(k, String(v));
    }
    for (const child of children) {
      if (typeof child === "string") node.appendChild(document.createTextNode(child));
      else if (child) node.appendChild(child);
    }
    return node;
  }

  function safeHttpUrl(raw) {
    if (!raw || typeof raw !== "string") return "";
    try {
      const parsed = new URL(raw, window.location.origin);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch (_) {}
    return "";
  }

  function announce(msg) {
    const live = document.getElementById("live-status");
    const toast = document.getElementById("toast-banner");
    if (live) live.textContent = msg;
    if (toast) {
      toast.textContent = msg;
      toast.hidden = false;
      clearTimeout(state.toastTimer);
      state.toastTimer = setTimeout(() => {
        toast.hidden = true;
      }, 3200);
    }
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, options);
    if (!resp.ok) {
      let detail = `Request failed (${resp.status})`;
      try {
        const body = await resp.json();
        if (body.detail) detail = body.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return resp.json();
  }

  // --- Tabs (accessible with hidden="until-found" + beforematch + keyboard arrow fallback) ---
  const tabButtons = [...document.querySelectorAll('.tablist [role="tab"], .tablist button')];
  const tabPanels = [...document.querySelectorAll('[role="tabpanel"]')];

  function selectTab(targetTab, focusTab = false) {
    for (const tab of tabButtons) {
      const selected = tab === targetTab;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
      tab.toggleAttribute("focusgroupstart", selected);
    }
    for (const panel of tabPanels) {
      const matches = panel.getAttribute("aria-labelledby") === targetTab.id;
      if (matches) {
        panel.removeAttribute("hidden");
        panel.setAttribute("tabindex", "0");
      } else {
        panel.setAttribute("hidden", "until-found");
        panel.removeAttribute("tabindex");
      }
    }
    targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (focusTab) targetTab.focus();
  }

  for (const tab of tabButtons) {
    tab.setAttribute("role", "tab");
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (e) => {
      if (!Object.hasOwn(HTMLElement.prototype, "focusGroup")) {
        const idx = tabButtons.indexOf(tab);
        if (e.key === "ArrowRight") {
          e.preventDefault();
          selectTab(tabButtons[(idx + 1) % tabButtons.length], true);
        } else if (e.key === "ArrowLeft") {
          e.preventDefault();
          selectTab(tabButtons[(idx - 1 + tabButtons.length) % tabButtons.length], true);
        } else if (e.key === "Home") {
          e.preventDefault();
          selectTab(tabButtons[0], true);
        } else if (e.key === "End") {
          e.preventDefault();
          selectTab(tabButtons[tabButtons.length - 1], true);
        }
      }
    });
  }

  for (const panel of tabPanels) {
    panel.addEventListener("beforematch", () => {
      const owner = document.getElementById(panel.getAttribute("aria-labelledby"));
      if (owner) selectTab(owner);
    });
  }

  // --- Dialog light-dismiss fallback & returnValue reset ---
  for (const dialog of document.querySelectorAll("dialog")) {
    dialog.addEventListener("close", () => {
      dialog.returnValue = "";
    });
    if (!("closedBy" in HTMLDialogElement.prototype) && dialog.getAttribute("closedby") === "any") {
      let pressedOutside = false;
      const isOutside = (e) => {
        const r = dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = isOutside(e);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && isOutside(e)) dialog.close();
      });
    }
  }

  // --- Color scheme override (dark-mode-toggle pattern) ---
  function initThemeSettings() {
    const meta = document.querySelector('meta[name="color-scheme"]');
    const radios = [...document.querySelectorAll('input[name="theme-mode"]')];
    const sysLabel = document.getElementById("theme-system-label");
    const mq = window.matchMedia("(prefers-color-scheme: dark)");

    const updateSystemLabel = () => {
      sysLabel.textContent = `System default (Currently ${mq.matches ? "dark" : "light"})`;
    };
    const syncRadios = () => {
      let stored = null;
      try {
        stored = localStorage.getItem("color-scheme");
      } catch (_) {}
      const mode = stored === "light" || stored === "dark" ? stored : "system";
      meta.content = mode === "system" ? "light dark" : mode;
      for (const r of radios) r.checked = r.value === mode;
      updateSystemLabel();
    };

    for (const r of radios) {
      r.addEventListener("change", () => {
        const sysCurrent = mq.matches ? "dark" : "light";
        try {
          if (r.value === "system" || r.value === sysCurrent) {
            localStorage.removeItem("color-scheme");
            meta.content = "light dark";
          } else {
            localStorage.setItem("color-scheme", r.value);
            meta.content = r.value;
          }
        } catch (_) {
          meta.content = r.value === "system" ? "light dark" : r.value;
        }
        announce(`Theme updated to ${r.value}`);
      });
    }

    mq.addEventListener("change", updateSystemLabel);
    window.addEventListener("storage", (e) => {
      if (e.key === "color-scheme") syncRadios();
    });
    syncRadios();
  }

  // --- Validation ARIA sync ---
  function initAriaValidation() {
    const linkError = (input, shown) => {
      const errorId = input.dataset.error;
      if (!errorId) return;
      const ids = (input.getAttribute("aria-describedby") || "")
        .split(/\s+/)
        .filter((id) => id && id !== errorId);
      if (shown) ids.push(errorId);
      if (ids.length) input.setAttribute("aria-describedby", ids.join(" "));
      else input.removeAttribute("aria-describedby");
    };
    const syncAria = (input) => {
      if (!input.matches?.("input, select, textarea")) return;
      const invalid = input.matches(":user-invalid");
      input.setAttribute("aria-invalid", invalid ? "true" : "false");
      linkError(input, invalid);
    };
    document.querySelectorAll("input, select, textarea").forEach(syncAria);
    document.addEventListener("blur", (e) => syncAria(e.target), true);
    document.addEventListener("input", (e) => syncAria(e.target), true);
    document.addEventListener("invalid", (e) => syncAria(e.target), true);
  }

  // --- Profile rendering ---
  function renderProfile() {
    const p = state.profile;
    if (!p) return;
    document.getElementById("hero-candidate-name").textContent = p.name;
    document.getElementById("summary-name").textContent = p.name;
    document.getElementById("summary-headline").textContent = p.headline;
    document.getElementById("summary-level").textContent = p.experience_level || "Fresher / Trainee";
    document.getElementById("summary-location").textContent =
      `${p.address || p.preferred_city || "Tamil Nadu"} • ${p.phone || ""} • ${p.email || ""}`;

    const chipsBox = document.getElementById("summary-skills");
    chipsBox.replaceChildren();
    for (const skill of (p.skills || []).slice(0, 8)) {
      chipsBox.appendChild(el("span", { className: "skill-chip", textContent: skill }));
    }

    const details = document.getElementById("resume-details-box");
    details.replaceChildren(
      el("p", { textContent: `Name: ${p.name} (${p.headline})` }),
      el("p", { textContent: `Contact: ${p.phone || "—"} | ${p.email || "—"}` }),
      el("p", { textContent: `Address: ${p.address || p.preferred_city || "Tamil Nadu"}` }),
      el("p", { textContent: `Education: ${(p.education || []).join(" | ") || "—"}` }),
      el("p", { textContent: `Training: ${(p.training || []).join(" | ") || "—"}` }),
      el("p", { textContent: `Extracted Skills: ${(p.skills || []).join(", ") || "—"}` }),
      el("p", { textContent: `Source Resume: ${p.source_file || "Default"}` })
    );
  }

  // --- Portal shortcuts rendering ---
  function renderPortalShortcuts() {
    const container = document.getElementById("portal-shortcuts");
    const links = state.portalShortcuts || {};
    const items = [
      ["Naukri Jobs", links.naukri],
      ["Indeed India", links.indeed],
      ["LinkedIn Jobs", links.linkedin],
      ["Foundit", links.foundit],
      ["TN Private Jobs Portal (Govt)", links.tn_private_jobs],
    ];
    container.replaceChildren();
    for (const [label, url] of items) {
      const safe = safeHttpUrl(url);
      if (!safe) continue;
      container.appendChild(
        el("a", {
          className: "btn btn-secondary btn-sm",
          href: safe,
          target: "_blank",
          rel: "noopener noreferrer",
          textContent: `${label} ↗`,
        })
      );
    }
    const cityVal = document.getElementById("city-input").value.trim() || "All Tamil Nadu";
    const domainSel = document.getElementById("domain-select");
    const domainText = domainSel.options[domainSel.selectedIndex]?.textContent || "All Domains";
    document.getElementById("portal-scope-label").textContent = `Filtered for ${cityVal} • ${domainText}`;
  }

  // --- Sortable companies table ---
  const companiesTable = document.getElementById("companies-table");
  function sortCompaniesTable(button) {
    const th = button.closest("th");
    const tbody = companiesTable.tBodies[0];
    const dir = th.getAttribute("aria-sort") === "descending" ? "ascending" : "descending";
    for (const cell of companiesTable.tHead.rows[0].cells) cell.removeAttribute("aria-sort");
    th.setAttribute("aria-sort", dir);

    const idx = th.cellIndex;
    const type = th.dataset.type || "text";
    const factor = dir === "ascending" ? 1 : -1;
    const val = (row) => row.cells[idx].dataset.value ?? row.cells[idx].textContent.trim();

    const rows = [...tbody.rows].sort((a, b) =>
      factor * (type === "number" ? Number(val(a)) - Number(val(b)) : collator.compare(val(a), val(b)))
    );

    const reorder = () => {
      for (const row of rows) {
        if (typeof tbody.moveBefore === "function") tbody.moveBefore(row, null);
        else tbody.appendChild(row);
      }
    };
    if (typeof companiesTable.startViewTransition === "function") {
      companiesTable.startViewTransition(reorder);
    } else {
      reorder();
    }
    announce(`Sorted by ${button.textContent.trim()}, ${dir}, ${rows.length} rows`);
  }

  companiesTable.addEventListener("command", (e) => {
    if (e.command === "--sort") sortCompaniesTable(e.source);
  });
  if (!("commandForElement" in HTMLButtonElement.prototype)) {
    for (const btn of companiesTable.tHead.querySelectorAll('button[command="--sort"]')) {
      btn.addEventListener("click", () => sortCompaniesTable(btn));
    }
  }

  // --- Render Directory Table ---
  function renderCompanies() {
    const tbody = document.getElementById("companies-tbody");
    tbody.replaceChildren();

    const list = state.companies;
    document.getElementById("count-directory").textContent = String(list.length);
    document.getElementById("kpi-companies").textContent = String(list.length);
    document.getElementById("kpi-top-score").textContent =
      list.length ? `${Math.max(...list.map((c) => c.match_score || 0))}%` : "—";

    const cityVal = document.getElementById("city-input").value.trim();
    document.getElementById("directory-status-text").textContent = list.length
      ? `Showing ${list.length} Tamil Nadu companies${cityVal ? ` matching "${cityVal}"` : ""}, sorted by resume fit.`
      : "No curated companies matched these filters. Try enabling 'Include nearby TN hubs' or click 'Live Web Search'!";

    if (!list.length) {
      const tr = el("tr", {}, [
        el("td", { colspan: "6", textContent: "No matching companies in directory. Click 'Live Web Search' to search any Tamil Nadu town or custom keyword." }),
      ]);
      tbody.appendChild(tr);
      return;
    }

    for (const c of list) {
      const careersUrl = safeHttpUrl(c.careers_url) || safeHttpUrl(c.website);
      const portalLinks = c.job_portal_links || {};
      const cityText = (c.cities || []).join(", ");

      const nameHeader = el("th", { scope: "row", "data-value": c.name }, [
        el("span", { className: "company-name-main", textContent: c.name }),
        el("span", { className: "company-area", textContent: c.address_area || cityText }),
      ]);
      if (c.source === "custom") {
        nameHeader.appendChild(el("span", { className: "badge", textContent: "Custom Saved" }));
      }

      const scoreCell = el("td", { "data-value": String(c.match_score || 0) }, [
        el("span", { className: "score-pill", textContent: `${c.match_score || 0}%` }),
      ]);

      const cityCell = el("td", { "data-value": cityText }, [
        el("div", { textContent: cityText }),
        c.city_match_type === "nearby"
          ? el("span", { className: "badge badge-warn", textContent: "Nearby Hub" })
          : null,
      ]);

      const domainCell = el("td", { "data-value": c.domain_label || c.domain }, [
        el("div", { textContent: c.domain_label || c.domain }),
        el("span", {
          className: c.fresher_friendly ? "badge badge-accent" : "badge",
          textContent: c.fresher_friendly ? "Fresher Friendly" : "Experienced",
        }),
      ]);

      const rolesUl = el("ul", { className: "role-list" });
      for (const r of (c.target_roles || []).slice(0, 3)) {
        rolesUl.appendChild(el("li", { textContent: r }));
      }
      const rolesCell = el("td", {}, [
        rolesUl,
        el("p", { className: "rationale-text", textContent: c.match_reason || c.notes || "" }),
      ]);

      const actionsDiv = el("div", { className: "cell-actions" });
      if (careersUrl) {
        actionsDiv.appendChild(
          el("a", {
            className: "btn btn-primary btn-sm",
            href: careersUrl,
            target: "_blank",
            rel: "noopener noreferrer",
            textContent: "Careers / Apply ↗",
          })
        );
      }
      const naukriUrl = safeHttpUrl(portalLinks.naukri);
      if (naukriUrl) {
        actionsDiv.appendChild(
          el("a", {
            className: "btn btn-secondary btn-sm",
            href: naukriUrl,
            target: "_blank",
            rel: "noopener noreferrer",
            textContent: "Naukri ↗",
          })
        );
      }

      const coverBtn = el("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        textContent: "Cover Email",
      });
      coverBtn.addEventListener("click", () => openCoverDialog(c));
      actionsDiv.appendChild(coverBtn);

      const trackBtn = el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        textContent: "+ Track",
      });
      trackBtn.addEventListener("click", () => openAppDialogFromCompany(c));
      actionsDiv.appendChild(trackBtn);

      if (c.source === "custom") {
        const delBtn = el("button", {
          type: "button",
          className: "btn btn-danger btn-sm",
          textContent: "Remove",
        });
        delBtn.addEventListener("click", () => deleteCustomCompany(c.id, c.name));
        actionsDiv.appendChild(delBtn);
      }

      const actionsCell = el("td", {}, [actionsDiv]);
      const tr = el("tr", {}, [nameHeader, scoreCell, cityCell, domainCell, rolesCell, actionsCell]);
      tbody.appendChild(tr);
    }
  }

  // --- Discovery rendering ---
  function renderDiscovery() {
    const webBox = document.getElementById("web-results-list");
    const osmBox = document.getElementById("osm-results-list");
    const web = state.discovery.web_results || [];
    const osm = state.discovery.osm_results || [];

    document.getElementById("count-discovery").textContent = String(web.length + osm.length);
    webBox.replaceChildren();
    osmBox.replaceChildren();

    if (!web.length) {
      webBox.appendChild(el("p", { className: "muted-text", textContent: "No web results loaded yet. Click 'Live Web Search' to query live company & job pages." }));
    } else {
      for (const item of web) {
        webBox.appendChild(buildDiscoveryCard(item));
      }
    }

    if (!osm.length) {
      osmBox.appendChild(el("p", { className: "muted-text", textContent: "No OpenStreetMap local hospital/pharmacy POIs loaded yet for this city." }));
    } else {
      for (const item of osm) {
        osmBox.appendChild(buildDiscoveryCard(item));
      }
    }
  }

  function buildDiscoveryCard(item) {
    const openUrl = safeHttpUrl(item.careers_url) || safeHttpUrl(item.website);
    const kindLabel = {
      "direct-career": "Direct Career Page",
      "company-site": "Company Website",
      "job-board": "Job Board Listing",
      "directory-list": "Industry List",
      "local-facility": "Local TN Facility",
    }[item.result_kind] || "Live Result";

    const actions = el("div", { className: "result-card-actions" });
    if (openUrl) {
      actions.appendChild(
        el("a", {
          className: "btn btn-primary btn-sm",
          href: openUrl,
          target: "_blank",
          rel: "noopener noreferrer",
          textContent: "Open / Apply ↗",
        })
      );
    }
    const saveBtn = el("button", {
      type: "button",
      className: "btn btn-secondary btn-sm",
      textContent: "Save to Directory",
    });
    saveBtn.addEventListener("click", () => saveDiscoveredCompany(item));
    actions.appendChild(saveBtn);

    const trackBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-sm",
      textContent: "+ Track",
    });
    trackBtn.addEventListener("click", () => openAppDialogFromCompany(item));
    actions.appendChild(trackBtn);

    const coverBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-sm",
      textContent: "Cover Email",
    });
    coverBtn.addEventListener("click", () => openCoverDialog(item));
    actions.appendChild(coverBtn);

    return el("article", { className: "result-card" }, [
      el("div", { className: "result-card-top" }, [
        el("h4", { className: "result-card-title", textContent: item.name || item.full_title }),
        el("span", { className: "score-pill", textContent: `${item.match_score || 0}%` }),
      ]),
      el("p", {
        className: "result-card-meta",
        textContent: `${kindLabel} • ${(item.cities || []).join(", ")} • ${item.match_reason || ""}`,
      }),
      el("p", { className: "result-card-meta", textContent: item.notes || "" }),
      actions,
    ]);
  }

  // --- Tracker rendering ---
  function renderTracker() {
    const tbody = document.getElementById("tracker-tbody");
    const summaryBox = document.getElementById("tracker-status-summary");
    const apps = state.applications || [];

    document.getElementById("count-tracker").textContent = String(apps.length);
    document.getElementById("kpi-apps-total").textContent = String(apps.length);
    const activeCount = apps.filter((a) => ["Applied", "Follow-up", "Interview", "Offer"].includes(a.status)).length;
    document.getElementById("kpi-apps-active").textContent = String(activeCount);

    const statuses = state.meta?.statuses || ["To Apply", "Applied", "Follow-up", "Interview", "Offer", "Archived"];
    summaryBox.replaceChildren();
    for (const st of statuses) {
      const cnt = apps.filter((a) => a.status === st).length;
      summaryBox.appendChild(el("span", { className: "skill-chip", textContent: `${st}: ${cnt}` }));
    }

    tbody.replaceChildren();
    if (!apps.length) {
      tbody.appendChild(
        el("tr", {}, [
          el("td", { colspan: "7", textContent: "No tracked applications yet. Click '+ Track' on any company or '+ Log Application' above." }),
        ])
      );
      return;
    }

    for (const app of apps) {
      const statusSel = el("select", {
        className: "tracker-status-select",
        "aria-label": `Status for ${app.company_name}`,
      });
      for (const st of statuses) {
        const opt = el("option", { value: st, textContent: st });
        if (st === app.status) opt.selected = true;
        statusSel.appendChild(opt);
      }
      statusSel.addEventListener("change", () => updateAppStatus(app.id, statusSel.value));

      const applyUrl = safeHttpUrl(app.apply_url);
      const actionWrap = el("div", { className: "cell-actions" });
      if (applyUrl) {
        actionWrap.appendChild(
          el("a", {
            className: "btn btn-secondary btn-sm",
            href: applyUrl,
            target: "_blank",
            rel: "noopener noreferrer",
            textContent: "Link ↗",
          })
        );
      }
      const editBtn = el("button", { type: "button", className: "btn btn-ghost btn-sm", textContent: "Edit" });
      editBtn.addEventListener("click", () => openAppDialogEdit(app));
      actionWrap.appendChild(editBtn);

      const delBtn = el("button", { type: "button", className: "btn btn-danger btn-sm", textContent: "Delete" });
      delBtn.addEventListener("click", () => deleteApplication(app.id, app.company_name));
      actionWrap.appendChild(delBtn);

      const tr = el("tr", {}, [
        el("th", { scope: "row", textContent: app.company_name }),
        el("td", { textContent: app.city }),
        el("td", { textContent: app.role }),
        el("td", {}, [statusSel]),
        el("td", {
          textContent: `Applied: ${app.applied_date || "—"} | Follow-up: ${app.follow_up_date || "—"}`,
        }),
        el("td", { textContent: [app.contact_info, app.notes].filter(Boolean).join(" — ") || "—" }),
        el("td", {}, [actionWrap]),
      ]);
      tbody.appendChild(tr);
    }
  }

  // --- API calls ---
  function currentFilterParams() {
    const params = new URLSearchParams();
    const city = document.getElementById("city-input").value.trim();
    const domain = document.getElementById("domain-select").value;
    const q = document.getElementById("keyword-input").value.trim();
    const nearby = document.getElementById("nearby-checkbox").checked;
    const fresher = document.getElementById("fresher-checkbox").checked;

    if (city) params.set("city", city);
    if (domain) params.set("domain", domain);
    if (q) params.set("q", q);
    params.set("include_nearby", nearby ? "true" : "false");
    params.set("fresher_only", fresher ? "true" : "false");
    return params;
  }

  function syncExportLinks() {
    const qs = currentFilterParams().toString();
    document.getElementById("export-xlsx-link").href = `/api/export/xlsx?${qs}`;
    document.getElementById("export-csv-link").href = `/api/export/csv?kind=companies&${qs}`;
  }

  async function refreshCompanies() {
    const params = currentFilterParams();
    syncExportLinks();
    const data = await apiJson(`/api/companies?${params.toString()}`);
    state.companies = data.companies || [];
    state.portalShortcuts = data.portal_shortcuts || {};
    if (
      !params.get("city") &&
      params.get("domain") === "all" &&
      !params.get("q") &&
      params.get("fresher_only") !== "true"
    ) {
      syncLocalCustomCompanies();
    }
    renderCompanies();
    renderPortalShortcuts();
  }

  async function runLiveDiscovery() {
    const city = document.getElementById("city-input").value.trim() || "Chennai";
    const domain = document.getElementById("domain-select").value;
    const q = document.getElementById("keyword-input").value.trim();

    selectTab(document.getElementById("tab-discovery"));
    const loader = document.getElementById("discovery-loading");
    loader.hidden = false;
    try {
      const params = new URLSearchParams({ city, domain, q, include_osm: "true" });
      const data = await apiJson(`/api/discover?${params.toString()}`);
      state.discovery = data;
      state.portalShortcuts = data.portal_shortcuts || state.portalShortcuts;
      renderDiscovery();
      renderPortalShortcuts();
      const total = (data.web_results?.length || 0) + (data.osm_results?.length || 0);
      const notePrefix = data.source_note ? `${data.source_note} ` : "";
      document.getElementById("discovery-status-text").textContent =
        `${notePrefix}Found ${data.web_results?.length || 0} organization/web links & ${data.osm_results?.length || 0} local facilities for "${city}".`;
      announce(`Found ${total} live results for ${city}`);
    } catch (err) {
      announce(`Live search failed: ${err.message}`);
    } finally {
      loader.hidden = true;
    }
  }

  async function saveDiscoveredCompany(item) {
    try {
      const saved = await apiJson("/api/companies/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: item.name,
          domain: item.domain || "medical-coding",
          cities: item.cities || ["Chennai"],
          address_area: item.address_area || "",
          website: item.website || "",
          careers_url: item.careers_url || "",
          target_roles: item.target_roles || ["Medical Coding Trainee"],
          fresher_friendly: Boolean(item.fresher_friendly),
          skills_keywords: item.skills_keywords || [],
          notes: item.notes || "",
        }),
      });
      const cached = readStorage(STORAGE_KEYS.customCompanies, []).filter((c) => c.id !== saved.id);
      cached.push(saved);
      writeStorage(STORAGE_KEYS.customCompanies, cached);
      await refreshCompanies();
      announce(`Saved ${item.name} to your Tamil Nadu directory.`);
    } catch (err) {
      announce(err.message);
    }
  }

  async function deleteCustomCompany(id, name) {
    try {
      await apiJson(`/api/companies/custom/${encodeURIComponent(id)}`, { method: "DELETE" });
      writeStorage(
        STORAGE_KEYS.customCompanies,
        readStorage(STORAGE_KEYS.customCompanies, []).filter((c) => c.id !== id)
      );
      await refreshCompanies();
      announce(`Removed ${name} from custom directory.`);
    } catch (err) {
      announce(err.message);
    }
  }

  async function refreshApplications() {
    const data = await apiJson("/api/applications");
    state.applications = data.applications || [];
    writeStorage(STORAGE_KEYS.apps, state.applications);
    renderTracker();
  }

  async function updateAppStatus(appId, status) {
    try {
      await apiJson(`/api/applications/${encodeURIComponent(appId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      await refreshApplications();
      announce(`Updated application status to ${status}.`);
    } catch (err) {
      announce(err.message);
    }
  }

  async function deleteApplication(appId, name) {
    try {
      await apiJson(`/api/applications/${encodeURIComponent(appId)}`, { method: "DELETE" });
      await refreshApplications();
      announce(`Deleted application for ${name}.`);
    } catch (err) {
      announce(err.message);
    }
  }

  // --- Dialogs ---
  const coverDialog = document.getElementById("cover-dialog");
  async function generateCoverDraft() {
    const payload = {
      company_name: document.getElementById("cover-company").value.trim(),
      city: document.getElementById("cover-city").value.trim() || "Chennai",
      role: document.getElementById("cover-role").value.trim() || "Medical Coding Trainee",
      domain: document.getElementById("cover-domain").value,
    };
    const data = await apiJson("/api/cover-letter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    document.getElementById("cover-subject").value = data.subject;
    document.getElementById("cover-body").value = data.email_body;
    document.getElementById("cover-short").value = data.short_message;
  }

  function preferredCompanyCity(company) {
    const activeCity = document.getElementById("city-input").value.trim();
    const list = company.cities || [];
    if (activeCity && list.some((c) => c.toLowerCase() === activeCity.toLowerCase())) {
      return activeCity;
    }
    return list[0] || activeCity || "Chennai";
  }

  async function openCoverDialog(company) {
    document.getElementById("cover-company").value = company.name || "";
    document.getElementById("cover-city").value = preferredCompanyCity(company);
    document.getElementById("cover-role").value =
      (company.target_roles && company.target_roles[0]) || "Medical Coding Trainee";
    const domSel = document.getElementById("cover-domain");
    domSel.value = ["medical-coding", "pharma-clinical", "hospitals-diagnostics"].includes(company.domain)
      ? company.domain
      : "medical-coding";
    coverDialog.dataset.applyUrl = safeHttpUrl(company.careers_url) || safeHttpUrl(company.website) || "";
    coverDialog.dataset.companyId = company.id || "";
    await generateCoverDraft();
    coverDialog.showModal();
  }

  document.getElementById("cover-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await generateCoverDraft();
      announce("Regenerated tailored cover letter.");
    } catch (err) {
      announce(err.message);
    }
  });

  document.getElementById("cover-track-btn").addEventListener("click", async () => {
    try {
      await apiJson("/api/applications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company_id: coverDialog.dataset.companyId || "",
          company_name: document.getElementById("cover-company").value.trim(),
          city: document.getElementById("cover-city").value.trim() || "Chennai",
          role: document.getElementById("cover-role").value.trim() || "Medical Coding Trainee",
          apply_url: coverDialog.dataset.applyUrl || "",
          status: "To Apply",
          notes: "Cover letter prepared.",
        }),
      });
      await refreshApplications();
      announce("Saved to Application Tracker.");
    } catch (err) {
      announce(err.message);
    }
  });

  for (const copyBtn of document.querySelectorAll("[data-copy-target]")) {
    copyBtn.addEventListener("click", async () => {
      const target = document.getElementById(copyBtn.dataset.copyTarget);
      if (!target) return;
      try {
        await navigator.clipboard.writeText(target.value);
        announce("Copied text to clipboard.");
      } catch (_) {
        target.select();
        announce("Selected text — press Ctrl+C to copy.");
      }
    });
  }

  // Add Custom Company dialog
  const companyDialog = document.getElementById("company-dialog");
  document.getElementById("open-add-company-btn").addEventListener("click", () => {
    companyDialog.showModal();
  });
  document.getElementById("company-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const payload = {
      name: form.name.value.trim(),
      domain: form.domain.value,
      cities: form.cities.value,
      careers_url: form.careers_url.value.trim(),
      website: form.website.value.trim(),
      target_roles: form.target_roles.value,
      notes: form.notes.value.trim(),
      fresher_friendly: form.fresher_friendly.checked,
    };
    try {
      const saved = await apiJson("/api/companies/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const cached = readStorage(STORAGE_KEYS.customCompanies, []).filter((c) => c.id !== saved.id);
      cached.push(saved);
      writeStorage(STORAGE_KEYS.customCompanies, cached);
      form.reset();
      companyDialog.close();
      await refreshCompanies();
      announce(`Added ${payload.name} to Tamil Nadu directory.`);
    } catch (err) {
      announce(err.message);
    }
  });

  // Application Tracker Dialog
  const appDialog = document.getElementById("app-dialog");
  function openAppDialogFromCompany(c) {
    document.getElementById("app-dialog-title").textContent = "Log Job Application";
    document.getElementById("app-id").value = "";
    document.getElementById("app-company").value = c.name || "";
    document.getElementById("app-city").value = preferredCompanyCity(c);
    document.getElementById("app-role").value = (c.target_roles && c.target_roles[0]) || "Medical Coding Trainee";
    document.getElementById("app-status").value = "To Apply";
    document.getElementById("app-applied-date").value = "";
    document.getElementById("app-followup-date").value = "";
    document.getElementById("app-url").value = safeHttpUrl(c.careers_url) || safeHttpUrl(c.website) || "";
    document.getElementById("app-contact").value = "";
    document.getElementById("app-notes").value = "";
    appDialog.showModal();
  }

  function openAppDialogEdit(app) {
    document.getElementById("app-dialog-title").textContent = "Edit Application";
    document.getElementById("app-id").value = app.id;
    document.getElementById("app-company").value = app.company_name;
    document.getElementById("app-city").value = app.city;
    document.getElementById("app-role").value = app.role;
    document.getElementById("app-status").value = app.status;
    document.getElementById("app-applied-date").value = app.applied_date || "";
    document.getElementById("app-followup-date").value = app.follow_up_date || "";
    document.getElementById("app-url").value = app.apply_url || "";
    document.getElementById("app-contact").value = app.contact_info || "";
    document.getElementById("app-notes").value = app.notes || "";
    appDialog.showModal();
  }

  document.getElementById("new-app-btn").addEventListener("click", () => {
    openAppDialogFromCompany({ name: "", cities: [document.getElementById("city-input").value.trim() || "Chennai"] });
  });

  document.getElementById("app-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const appId = document.getElementById("app-id").value.trim();
    const payload = {
      company_name: document.getElementById("app-company").value.trim(),
      city: document.getElementById("app-city").value.trim(),
      role: document.getElementById("app-role").value.trim(),
      status: document.getElementById("app-status").value,
      applied_date: document.getElementById("app-applied-date").value,
      follow_up_date: document.getElementById("app-followup-date").value,
      apply_url: document.getElementById("app-url").value.trim(),
      contact_info: document.getElementById("app-contact").value.trim(),
      notes: document.getElementById("app-notes").value.trim(),
    };
    try {
      if (appId) {
        await apiJson(`/api/applications/${encodeURIComponent(appId)}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        announce("Updated application.");
      } else {
        await apiJson("/api/applications", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        announce(`Tracked application for ${payload.company_name}.`);
      }
      appDialog.close();
      await refreshApplications();
    } catch (err) {
      announce(err.message);
    }
  });

  // Resume Dialog
  const resumeDialog = document.getElementById("resume-dialog");
  document.getElementById("open-resume-btn").addEventListener("click", () => resumeDialog.showModal());

  document.getElementById("resume-upload-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("resume-file-input");
    if (!fileInput.files || !fileInput.files[0]) return;
    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    try {
      state.profile = await apiJson("/api/resume/upload", { method: "POST", body: formData });
      writeStorage(STORAGE_KEYS.profile, state.profile);
      renderProfile();
      await refreshCompanies();
      announce(`Loaded resume for ${state.profile.name} and updated match scores.`);
    } catch (err) {
      announce(err.message);
    }
  });

  document.getElementById("reset-resume-btn").addEventListener("click", async () => {
    try {
      state.profile = await apiJson("/api/profile/reset", { method: "POST" });
      writeStorage(STORAGE_KEYS.profile, null);
      renderProfile();
      await refreshCompanies();
      announce("Restored default candidate profile.");
    } catch (err) {
      announce(err.message);
    }
  });

  // Settings Dialog
  const settingsDialog = document.getElementById("settings-dialog");
  document.getElementById("open-settings-btn").addEventListener("click", () => settingsDialog.showModal());

  // Filter form & quick city chips
  document.getElementById("filter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await refreshCompanies();
    announce(`Updated results (${state.companies.length} companies).`);
  });

  document.getElementById("live-discover-btn").addEventListener("click", runLiveDiscovery);
  document.getElementById("panel-discover-trigger").addEventListener("click", runLiveDiscovery);

  const cityInput = document.getElementById("city-input");
  const chipButtons = [...document.querySelectorAll(".chip-btn")];
  function syncChipPressed() {
    const val = cityInput.value.trim().toLowerCase();
    for (const btn of chipButtons) {
      btn.setAttribute("aria-pressed", btn.dataset.city.toLowerCase() === val ? "true" : "false");
    }
  }
  for (const btn of chipButtons) {
    btn.addEventListener("click", async () => {
      cityInput.value = btn.dataset.city;
      syncChipPressed();
      await refreshCompanies();
    });
  }
  cityInput.addEventListener("input", syncChipPressed);

  document.getElementById("reset-filters-btn").addEventListener("click", async () => {
    document.getElementById("city-input").value = "";
    document.getElementById("domain-select").value = "all";
    document.getElementById("keyword-input").value = "";
    document.getElementById("nearby-checkbox").checked = true;
    document.getElementById("fresher-checkbox").checked = false;
    syncChipPressed();
    await refreshCompanies();
    announce("Filters reset to show all Tamil Nadu companies.");
  });

  // --- Backup & Restore Tracker JSON ---
  document.getElementById("backup-json-btn").addEventListener("click", () => {
    const payload = {
      exported_at: new Date().toISOString(),
      applications: state.applications,
      custom_companies: readStorage(STORAGE_KEYS.customCompanies, []),
      profile: readStorage(STORAGE_KEYS.profile, null),
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `TN_Job_Tracker_Backup_${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    announce("Downloaded tracker backup (.json).");
  });

  const restoreInput = document.getElementById("restore-json-input");
  document.getElementById("restore-json-btn").addEventListener("click", () => restoreInput.click());
  restoreInput.addEventListener("change", async () => {
    const file = restoreInput.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const apps = Array.isArray(parsed) ? parsed : (parsed.applications || []);
      const customs = Array.isArray(parsed) ? [] : (parsed.custom_companies || []);
      const prof = Array.isArray(parsed) ? null : (parsed.profile || null);
      const synced = await apiJson("/api/tracker/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          applications: apps,
          custom_companies: customs,
          profile: prof,
          force_profile: Boolean(prof),
        }),
      });
      state.applications = synced.applications || [];
      writeStorage(STORAGE_KEYS.apps, state.applications);
      writeStorage(STORAGE_KEYS.customCompanies, synced.custom_companies || []);
      if (prof) {
        writeStorage(STORAGE_KEYS.profile, synced.profile);
        state.profile = synced.profile;
        renderProfile();
      }
      renderTracker();
      await refreshCompanies();
      announce(`Restored ${state.applications.length} tracked applications.`);
    } catch (err) {
      announce(`Restore failed: ${err.message}`);
    } finally {
      restoreInput.value = "";
    }
  });

  // --- Bootstrap ---
  async function init() {
    initThemeSettings();
    initAriaValidation();
    try {
      const savedApps = readStorage(STORAGE_KEYS.apps, []);
      const savedCustom = readStorage(STORAGE_KEYS.customCompanies, []);
      const savedProfile = readStorage(STORAGE_KEYS.profile, null);

      let profile;
      let syncedApps = null;
      if (savedApps.length || savedCustom.length || savedProfile) {
        const synced = await apiJson("/api/tracker/sync", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            applications: savedApps,
            custom_companies: savedCustom,
            profile: savedProfile,
          }),
        });
        syncedApps = synced.applications || [];
        profile = synced.profile;
        writeStorage(STORAGE_KEYS.apps, syncedApps);
        writeStorage(STORAGE_KEYS.customCompanies, synced.custom_companies || []);
      }

      const [meta, activeProfile] = await Promise.all([
        apiJson("/api/meta"),
        profile ? Promise.resolve(profile) : apiJson("/api/profile"),
      ]);
      state.meta = meta;
      state.profile = activeProfile;

      const datalist = document.getElementById("tn-places-list");
      const places = new Set([...(meta.hubs || []).map((h) => h.city), ...(meta.districts || [])]);
      for (const place of places) {
        datalist.appendChild(el("option", { value: place }));
      }

      renderProfile();
      syncChipPressed();
      if (syncedApps !== null) {
        state.applications = syncedApps;
        renderTracker();
        await refreshCompanies();
      } else {
        await Promise.all([refreshCompanies(), refreshApplications()]);
      }
    } catch (err) {
      announce(`Startup error: ${err.message}`);
    }
  }

  init();
})();

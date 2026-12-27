/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* Tabs, update notice, About. */
(function () {
  "use strict";

  const { $, api } = window.Dash;
  const PREF_TAB = "dashboard.tab";
  const TABS = ["cpu", "gpu", "memory", "fans", "storage", "battery", "network", "connections"];
  const PATH_KEYS = {
    app: ["pathApp", "pathAppHint"],
    data: ["pathData", "pathDataHint"],
    settings: ["pathSettings", "pathSettingsHint"],
  };
  function tAbout(key, vars) {
    return window.DashI18n.t(key, vars);
  }

  function currentLang() {
    return window.DashI18n.getLang();
  }

  let openDoc = "";
  let aboutVer = "";
  let aboutPaths = [];
  let bannerInfo = null;

  function showTab(tab) {
    let key = TABS.includes(tab) ? tab : "storage";
    if (document.querySelector(`.mode-tab[data-tab="${key}"]`)?.hidden) key = "storage";
    document.querySelectorAll(".mode-tab").forEach((b) => {
      const on = b.dataset.tab === key;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
    });
    document.querySelectorAll("[data-tab-panel]").forEach((p) => {
      p.hidden = p.dataset.tabPanel !== key;
    });
    localStorage.setItem(PREF_TAB, key);
    window.Dash.network.setVisible(key === "network");
    window.Dash.connections.setVisible(key === "connections");
    window.Dash.system.setTab(key);
  }

  function hideBanner() {
    const bar = $("releaseBanner");
    if (!bar) return;
    bar.hidden = true;
    bar.replaceChildren();
  }

  function showBanner(info) {
    const bar = $("releaseBanner");
    if (!bar || !info || !info.updateAvailable) return;
    bannerInfo = info;
    const remote = String(info.remote || "");
    try {
      if (sessionStorage.getItem("dashboardReleaseDismissed") === remote) return;
    } catch (_) {}
    bar.replaceChildren();
    const text = document.createElement("div");
    text.className = "release-banner-text";
    const title = document.createElement("strong");
    title.textContent = tAbout("releaseNew");
    const detail = document.createElement("span");
    const local = String(info.local || "");
    detail.textContent = local
      ? tAbout("releaseDetail", { ver: remote, local })
      : tAbout("releaseDetailShort", { ver: remote });
    text.append(title, detail);
    const actions = document.createElement("div");
    actions.className = "release-banner-actions";
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn small";
    open.textContent = tAbout("releaseOpen");
    open.addEventListener("click", async () => {
      const bridge = api();
      try {
        if (bridge && bridge.open_release_page) await bridge.open_release_page(info.releaseUrl || "");
      } catch (_) {}
    });
    const close = document.createElement("button");
    close.type = "button";
    close.className = "release-dismiss";
    close.setAttribute("aria-label", tAbout("releaseClose"));
    close.textContent = "×";
    close.addEventListener("click", () => {
      try {
        sessionStorage.setItem("dashboardReleaseDismissed", remote);
      } catch (_) {}
      hideBanner();
    });
    actions.append(open, close);
    bar.append(text, actions);
    bar.hidden = false;
  }

  async function checkRelease(bridge) {
    if (!bridge || !bridge.check_latest_release) return;
    let info;
    try {
      info = await bridge.check_latest_release();
    } catch (_) {
      return;
    }
    if (!info || info.skipped || !info.ok || !info.updateAvailable) return;
    showBanner(info);
  }

  function setUpdateBoxes(on) {
    const side = $("chkGithubUpdates");
    const about = $("aboutChkUpdates");
    if (side) side.checked = on;
    if (about) about.checked = on;
  }

  async function setUpdatePref(on) {
    const bridge = api();
    setUpdateBoxes(on);
    try {
      if (bridge && bridge.set_update_check_pref) await bridge.set_update_check_pref(on);
    } catch (_) {
      setUpdateBoxes(!on);
      return;
    }
    if (!on) hideBanner();
  }

  function applyAboutChrome() {
    window.DashI18n.applyDom();
    if (aboutVer) $("aboutVersion").textContent = tAbout("version", { ver: aboutVer });
  }

  async function chooseLang(next) {
    if (next === currentLang()) return;
    window.DashI18n.setLang(next);
    renderPaths(aboutPaths);
    const bridge = api();
    try {
      if (bridge && bridge.set_suite_language) await bridge.set_suite_language(next);
    } catch (_) {}
    if (openDoc) await showLegal(openDoc);
  }

  async function showLegal(name) {
    const bridge = api();
    const body = $("aboutLegalBody");
    if (!body || !bridge || !bridge.get_legal_document) return;
    openDoc = name;
    document.querySelectorAll(".about-legal-links [data-doc]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.doc === name);
    });
    let res;
    try {
      res = await bridge.get_legal_document(name, currentLang());
    } catch (_) {
      res = null;
    }
    body.hidden = false;
    body.textContent = res && res.ok ? res.text : tAbout("docFail");
  }

  function renderPaths(paths) {
    const list = $("aboutPathsList");
    if (!list) return;
    list.replaceChildren();
    (paths || []).forEach((entry) => {
      const row = document.createElement("div");
      row.className = "about-path";
      const label = document.createElement("span");
      label.className = "about-path-label";
      const keys = PATH_KEYS[entry.id] || [];
      label.textContent = keys[0] ? tAbout(keys[0]) : (entry.label || "");
      const path = document.createElement("code");
      path.textContent = entry.path || "";
      const hint = document.createElement("span");
      hint.className = "about-note";
      hint.textContent = keys[1] ? tAbout(keys[1]) : (entry.hint || "");
      const copy = document.createElement("button");
      copy.type = "button";
      copy.className = "btn small";
      copy.textContent = tAbout("copy");
      copy.addEventListener("click", async () => {
        const bridge = api();
        const hintEl = $("aboutPathCopyHint");
        try {
          const res = bridge && bridge.copy_about_path ? await bridge.copy_about_path(entry.id || "") : null;
          if (hintEl) {
            hintEl.hidden = !(res && res.ok);
            if (res && res.ok) hintEl.textContent = tAbout("copiedPath");
          }
        } catch (_) {}
      });
      row.append(label, path, hint, copy);
      list.append(row);
    });
  }

  async function fillAbout() {
    const bridge = api();
    if (!bridge) return;
    try {
      const pref = bridge.get_update_check_pref ? await bridge.get_update_check_pref() : null;
      if (pref) {
        setUpdateBoxes(pref.checkGithubUpdates === true);
        if (pref.repoUrl) $("aboutRepoUrl").value = pref.repoUrl;
      }
    } catch (_) {}
    try {
      const ver = bridge.get_version ? await bridge.get_version() : null;
      if (ver && ver.ok) {
        aboutVer = String(ver.version || "");
        $("version").textContent = `v${aboutVer}`;
      }
    } catch (_) {}
    try {
      const paths = bridge.get_about_local_paths ? await bridge.get_about_local_paths() : null;
      if (paths && paths.ok) aboutPaths = paths.paths || [];
    } catch (_) {}
    applyAboutChrome();
    renderPaths(aboutPaths);
    if (openDoc) await showLegal(openDoc);
  }

  function wireAbout() {
    const side = $("chkGithubUpdates");
    const aboutBox = $("aboutChkUpdates");
    side?.addEventListener("change", () => setUpdatePref(side.checked));
    aboutBox?.addEventListener("change", () => setUpdatePref(aboutBox.checked));
    $("btnAbout")?.addEventListener("click", async () => {
      await fillAbout();
      const dlg = $("aboutDialog");
      if (dlg && typeof dlg.showModal === "function") dlg.showModal();
    });
    $("btnCopyRepo")?.addEventListener("click", async () => {
      const bridge = api();
      const hint = $("aboutCopyHint");
      try {
        const res = bridge && bridge.copy_repo_url ? await bridge.copy_repo_url() : null;
        if (hint) hint.hidden = !(res && res.ok);
      } catch (_) {}
    });
    const onLangClick = async (ev) => {
      const btn = ev.target.closest("[data-lang]");
      if (!btn) return;
      await chooseLang(btn.dataset.lang === "en" ? "en" : "fr");
    };
    $("langSwitch")?.addEventListener("click", onLangClick);
    $("legalLang")?.addEventListener("click", onLangClick);
    document.addEventListener("dash:lang", () => {
      applyAboutChrome();
      renderPaths(aboutPaths);
      const bar = $("releaseBanner");
      if (bannerInfo && bar && !bar.hidden) showBanner(bannerInfo);
    });
    document.querySelector(".about-legal-links")?.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-doc]");
      if (!btn) return;
      showLegal(btn.dataset.doc || "");
    });
  }

  function boot() {
    document.querySelectorAll(".mode-tab").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
    window.Dash.system.boot();
    window.Dash.storage.boot();
    window.Dash.network.boot();
    window.Dash.connections.boot();
    window.Dash.diagnostic.boot();
    showTab(localStorage.getItem(PREF_TAB));
    wireAbout();
    const bridge = api();
    if (bridge && bridge.get_version) {
      bridge.get_version().then((r) => {
        if (!r || !r.ok) return;
        $("version").textContent = `v${r.version}`;
        $("hubVersion").textContent = r.version;
      });
    }
    if (bridge && bridge.get_update_check_pref) {
      bridge.get_update_check_pref().then((pref) => {
        if (!pref) return;
        setUpdateBoxes(pref.checkGithubUpdates === true);
        window.DashI18n.setLang(pref.language === "en" ? "en" : "fr");
      }).catch(() => {});
    }
    void checkRelease(bridge);
  }

  window.Dash.bootPrivacy();
  if (api()) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();

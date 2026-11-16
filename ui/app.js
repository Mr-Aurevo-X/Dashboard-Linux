/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Tabs + boot. */
(function () {
  "use strict";

  const { $, api } = window.Dash;
  const PREF_TAB = "dashboard.tab";
  const TABS = ["cpu", "gpu", "memory", "fans", "storage", "battery", "network", "connections"];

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

  function boot() {
    document.querySelectorAll(".mode-tab").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
    window.Dash.system.boot();
    window.Dash.storage.boot();
    window.Dash.network.boot();
    window.Dash.connections.boot();
    showTab(localStorage.getItem(PREF_TAB));
    const a = api();
    if (a && a.get_version) {
      a.get_version().then((r) => r && r.ok && ($("version").textContent = `v${r.version}`));
    }
  }

  window.Dash.bootPrivacy();
  if (api()) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();

/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* "Export a diagnostic" button: the host asks where to save, writes the report and shows its folder. */
(function () {
  "use strict";

  const D = window.Dash;
  let busy = false;

  async function run() {
    const a = D.api();
    const btn = D.$("btnDiag");
    if (busy || !a || !a.export_diagnostic) return;
    busy = true;
    btn.disabled = true;
    btn.textContent = D.t("diagBusy");
    try {
      const res = await a.export_diagnostic();
      if (res && res.ok) {
        D.toast(D.t("diagDone", { sensors: res.sensors, gpus: res.gpus, fans: res.fans }), "add");
      } else if (!res || !res.cancelled) {
        D.toast(D.t("diagFail", { error: D.engineText(res && res.error) || "?" }), "remove");
      }
    } catch (err) {
      D.toast(D.t("diagFail", { error: String(err) }), "remove");
    } finally {
      busy = false;
      btn.disabled = false;
      btn.textContent = D.t("diagBtn");
    }
  }

  function boot() {
    D.$("btnDiag")?.addEventListener("click", run);
  }

  D.diagnostic = { boot };
})();

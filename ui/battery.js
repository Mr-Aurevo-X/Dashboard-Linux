/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Battery tab: shown only when a battery exists. Charge / wear gauges, 60 s history, capacity and cycles. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, fmtNum, fmtDuration, cssVar } = D;

  const HISTORY = 60;
  const STATE_KEY = { charging: "batCharging", discharging: "batDischarging", ac: "batAc", idle: "batIdle" };
  const stateLabel = (s) => (STATE_KEY[s] ? D.t(STATE_KEY[s]) : "");
  const hist = { charge: [] };
  let visible = false;
  let last = null;
  let setKpi = null;

  for (const id of ["batGauge", "batHealthGauge"]) $(id).innerHTML = D.gaugeMarkup();

  const fmtPower = (mw) => (mw ? `${mw > 0 ? "+" : ""}${D.numFixed(mw / 1000, 1)} W` : "—");
  const fmtWh = (mwh) => (mwh ? `${D.numFixed(mwh / 1000, 1)} Wh` : "—");

  function tabButton() {
    return document.querySelector('.mode-tab[data-tab="battery"]');
  }

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("batKpis"), [
      { id: "power", i18n: "kpiPower", color: "#f0b446" },
      { id: "time", i18n: "kpiTime", color: "#2fd6b5" },
      { id: "volt", i18n: "kpiVolt", color: "#3fb8ff" },
      { id: "cycles", i18n: "kpiCycles", color: "#b06bff" },
      { id: "capacity", i18n: "kpiCapacity", color: "#7c6cff" },
      { id: "chem", i18n: "kpiChem", color: "#ff6e3c" },
    ]);
  }

  function update(res) {
    const b = res.battery;
    const btn = tabButton();
    if (btn) btn.hidden = !b;
    if (!b) {
      if (document.querySelector(".mode-tab.active")?.dataset.tab === "battery") {
        document.querySelector('[data-tab="storage"]').click();
      }
      return;
    }
    last = b;
    hist.charge.push(b.percent ?? 0);
    if (hist.charge.length > HISTORY) hist.charge.shift();
    $("batSideCharge").textContent = b.percent != null ? `${b.percent} %` : "—";
    $("batSideState").textContent = stateLabel(b.state) || "—";
    $("batSidePower").textContent = fmtPower(b.rate_mw);
    $("batSideTime").textContent = b.remaining_s ? fmtDuration(b.remaining_s) : "—";
    if (visible) render(b);
  }

  function render(b) {
    ensureKpis();
    $("batMeta").textContent = [stateLabel(b.state), b.chemistry].filter(Boolean).join(" · ");
    const g = $("batGauge");
    D.setSegments(g, (b.percent ?? 0) / 100);
    D.setReadout(g, b.percent ?? "—", "%", fmtPower(b.rate_mw));
    const health = b.health != null ? Math.min(100, b.health) : 0;
    const hg = $("batHealthGauge");
    D.setSegments(hg, health / 100);
    D.setReadout(hg, b.health ?? "—", "%", b.design_mwh ? `${fmtWh(b.full_mwh)} / ${fmtWh(b.design_mwh)}` : "");
    D.drawChart($("batChart"), [{ data: hist.charge, color: cssVar("--bat-c") }], { history: HISTORY });
    setKpi("power", fmtPower(b.rate_mw));
    setKpi("time", b.remaining_s ? fmtDuration(b.remaining_s) : "—");
    setKpi("volt", b.voltage_mv ? `${D.numFixed(b.voltage_mv / 1000, 2)} V` : "—");
    setKpi("cycles", b.cycles != null ? fmtNum(b.cycles) : "—");
    setKpi("capacity", b.full_mwh ? `${fmtWh(b.full_mwh)} / ${fmtWh(b.design_mwh)}` : "—");
    setKpi("chem", b.chemistry || "—");
  }

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => visible && last && render(last));
  document.addEventListener("dash:lang", () => {
    if (last) {
      $("batSideState").textContent = stateLabel(last.state) || "—";
      if (visible) render(last);
    }
  });
  D.battery = { update, setVisible };
})();

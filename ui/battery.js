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
  const STATE = { charging: "En charge", discharging: "Sur batterie", ac: "Sur secteur", idle: "Inactif" };
  const hist = { charge: [] };
  let visible = false;
  let last = null;
  let setKpi = null;

  for (const id of ["batGauge", "batHealthGauge"]) $(id).innerHTML = D.gaugeMarkup();

  const fmtPower = (mw) => (mw ? `${mw > 0 ? "+" : ""}${(mw / 1000).toFixed(1).replace(".", ",")} W` : "—");
  const fmtWh = (mwh) => (mwh ? `${(mwh / 1000).toFixed(1).replace(".", ",")} Wh` : "—");

  function tabButton() {
    return document.querySelector('.mode-tab[data-tab="battery"]');
  }

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("batKpis"), [
      { id: "power", label: "Puissance", color: "#f0b446" },
      { id: "time", label: "Autonomie", color: "#2fd6b5" },
      { id: "volt", label: "Tension", color: "#3fb8ff" },
      { id: "cycles", label: "Cycles", color: "#b06bff" },
      { id: "capacity", label: "Capacité", color: "#7c6cff" },
      { id: "chem", label: "Technologie", color: "#ff6e3c" },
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
    $("batSideState").textContent = STATE[b.state] || "—";
    $("batSidePower").textContent = fmtPower(b.rate_mw);
    $("batSideTime").textContent = b.remaining_s ? fmtDuration(b.remaining_s) : "—";
    if (visible) render(b);
  }

  function render(b) {
    ensureKpis();
    $("batMeta").textContent = [STATE[b.state], b.chemistry].filter(Boolean).join(" · ");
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
    setKpi("volt", b.voltage_mv ? `${(b.voltage_mv / 1000).toFixed(2).replace(".", ",")} V` : "—");
    setKpi("cycles", b.cycles != null ? fmtNum(b.cycles) : "—");
    setKpi("capacity", b.full_mwh ? `${fmtWh(b.full_mwh)} / ${fmtWh(b.design_mwh)}` : "—");
    setKpi("chem", b.chemistry || "—");
  }

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => visible && last && render(last));
  D.battery = { update, setVisible };
})();

/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* GPU tab: usage / temperature / VRAM / clock-or-power gauges, 60 s history, engines, limiters, specs, top processes. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, esc, fmtBytes, fmtNum, fmtPct, fmtMHz, fmtTemp, fmtVolt, colorAt, heatAt, cssVar } = D;

  const HISTORY = 60;
  const hist = { usage: [], vram: [], temp: [] };
  let visible = false;
  let setKpi = null;
  let last = null;
  let specsKey = "";

  for (const id of ["gpuGauge", "gpuTempGauge", "gpuVramGauge", "gpuClockGauge"]) $(id).innerHTML = D.gaugeMarkup();

  const pcieLabel = (gen, width) => (gen ? `PCIe ${gen}.0 x${width}` : "");
  const fmtW = (w) => `${Math.round(w)} W`;
  const fmtRate = (bytesPerSec) => `${fmtBytes(bytesPerSec)}/s`;
  const fmtWh = (wh) => (wh == null ? "—" : `${wh.toFixed(wh < 10 ? 2 : 1).replace(".", ",")} Wh`);

  function vramPair(used, total) {
    const [nu, uu] = fmtBytes(used).split(" ");
    const [nt, ut] = fmtBytes(total).split(" ");
    return uu === ut ? `${nu} / ${nt} ${ut}` : `${nu} ${uu} / ${nt} ${ut}`;
  }

  function powerOf(g, s) {
    return g?.power_w ?? s?.power ?? null;
  }

  function fanText(g, s) {
    const rpm = s?.fan_rpm?.[0];
    const pct = g?.fans_pct?.[0];
    if (rpm == null && pct == null) return "—";
    if (!rpm && !pct) return "arrêt (0 dB)";
    return [rpm != null ? `${fmtNum(rpm)} tr/min` : "", pct != null ? `${pct} %` : ""].filter(Boolean).join(" · ");
  }

  function setSpecs(g) {
    const key = `${g.name}|${g.driver}|${g.pcie_gen}|${g.pcie_width}`;
    if (key === specsKey) return;
    specsKey = key;
    $("gpuName").textContent = g.name;
    $("gpuMeta").textContent = [
      g.vram_total ? `${Math.round(g.vram_total / 1024 ** 3)} Go VRAM` : "",
      g.driver && `pilote ${g.driver}`,
      pcieLabel(g.pcie_gen, g.pcie_width),
    ].filter(Boolean).join(" · ");
    const t = g.thresholds || {};
    D.specList($("gpuSpecs"), [
      ["Fabricant", g.vendor],
      ["Mémoire vidéo", g.vram_total ? fmtBytes(g.vram_total) : ""],
      ["Pilote", g.driver],
      ["VBIOS", g.vbios],
      ["Lien PCIe", [
        pcieLabel(g.pcie_gen, g.pcie_width),
        g.pcie_max_gen && (g.pcie_max_gen !== g.pcie_gen || g.pcie_max_width !== g.pcie_width) ? `max ${g.pcie_max_gen}.0 x${g.pcie_max_width}` : "",
      ].filter(Boolean).join(" · ")],
      ["Fréquence GPU max", g.max_clocks?.graphics ? fmtMHz(g.max_clocks.graphics) : ""],
      ["Fréquence mémoire max", g.max_clocks?.memory ? fmtMHz(g.max_clocks.memory) : ""],
      ["Limite de puissance", g.power_default_w ? `${fmtW(g.power_default_w)} (${Math.round(g.power_min_w)}–${Math.round(g.power_max_w)})` : ""],
      ["Ralentissement thermique", t.slowdown ? fmtTemp(t.slowdown) : ""],
      ["Arrêt thermique", t.shutdown ? fmtTemp(t.shutdown) : ""],
    ]);
  }

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("gpuKpis"), [
      { id: "memclk", label: "Fréq. mémoire", color: "#3fb8ff" },
      { id: "memctrl", label: "Contrôleur mémoire", color: "#7c6cff" },
      { id: "fan", label: "Ventilateur", color: "#4fd1ff" },
      { id: "volt", label: "Tension", color: "#f0b446" },
      { id: "rx", label: "PCIe ↓", color: "#2fd6b5" },
      { id: "tx", label: "PCIe ↑", color: "#b06bff" },
      { id: "enc", label: "Encodeur", color: "#ff6e3c" },
      { id: "dec", label: "Décodeur", color: "#ff2d55" },
      { id: "memtemp", label: "Temp. mémoire", color: "#8be04e" },
      { id: "energy", label: "Énergie (session)", color: "#f0b446" },
    ]);
  }

  function renderEngines(list) {
    $("gpuEngines").innerHTML = list.length
      ? list
          .map((e) => {
            const f = Math.min(1, e.usage / 100);
            return (
              `<div class="engine"><div class="top-row"><span class="top-label"><b>${esc(e.label)}</b></span>` +
              `<span class="top-meta mono">${fmtPct(e.usage, 1)}</span></div>` +
              `<div class="top-bar"><i style="width:${(f * 100).toFixed(1)}%;--c:${colorAt(f)}"></i></div></div>`
            );
          })
          .join("")
      : '<p class="muted">Compteurs moteurs indisponibles.</p>';
  }

  function renderThrottle(list) {
    const active = list.filter((r) => r.on && r.id !== "idle");
    $("gpuThrottle").innerHTML = list
      .map((r) => `<span class="feat${r.on ? (r.id === "idle" ? " on" : " is-warn") : ""}">${esc(r.label)}</span>`)
      .join("");
    const thermal = active.some((r) => r.id.includes("thermal") || r.id === "hw_slowdown" || r.id === "power_brake");
    $("gpuThrottleNote").textContent = !list.length
      ? "Non pris en charge par cette carte."
      : thermal
        ? "Le GPU baisse sa fréquence pour se protéger : vérifie la ventilation."
        : active.some((r) => r.id === "power")
          ? "Limité par sa puissance max — normal en pleine charge."
          : list.find((r) => r.id === "idle")?.on
            ? "Au repos : fréquence basse pour économiser l'énergie."
            : "Aucun limiteur actif : le GPU peut monter à sa fréquence max.";
  }

  function renderProcs(list) {
    const top = Math.max(1, ...list.map((p) => p.usage));
    $("gpuProcs").innerHTML = list
      .map((p) =>
        `<tr><td>${esc(p.name)}</td><td class="mono num">${p.pid}</td>` +
        `<td class="bar-cell"><div class="mini-bar"><i style="width:${((p.usage / Math.max(top, 25)) * 100).toFixed(1)}%;--c:${colorAt(p.usage / 100)}"></i></div><span class="mono">${fmtPct(p.usage, 1)}</span></td>` +
        `<td class="mono num">${p.vram ? fmtBytes(p.vram) : "—"}</td></tr>`
      )
      .join("") || '<tr><td colspan="4" class="muted">Aucun processus n\'utilise le GPU.</td></tr>';
  }

  function update(res) {
    const g = res.gpu?.gpus?.[0];
    const s = res.sensors?.gpu;
    last = res;
    if (g) {
      hist.usage.push(g.usage ?? 0);
      hist.vram.push(g.vram_total ? (g.vram_used / g.vram_total) * 100 : 0);
      hist.temp.push(g.temp ?? 0);
      for (const k of Object.keys(hist)) if (hist[k].length > HISTORY) hist[k].shift();
      $("gpuSideUsage").textContent = fmtPct(g.usage);
      $("gpuSideTemp").textContent = fmtTemp(g.temp);
      $("gpuSideHot").textContent = fmtTemp(s?.hotspot);
      $("gpuSideVram").textContent = vramPair(g.vram_used, g.vram_total);
      $("gpuSideClock").textContent = fmtMHz(g.clocks.graphics);
      $("gpuSideFan").textContent = fanText(g, s);
      $("gpuSidePstate").textContent = g.pstate >= 0 ? `P${g.pstate}` : "—";
    }
    if (visible) render(res);
  }

  function render(res) {
    const g = res.gpu?.gpus?.[0];
    const s = res.sensors?.gpu || {};
    const hint = $("gpuHint");
    hint.hidden = Boolean(g);
    if (!g) {
      hint.textContent = "Capteurs NVIDIA (NVML) indisponibles (pilote mis à jour sans redémarrage ?) : seules les données DRM sont affichées.";
      $("gpuGauges").hidden = true;
    } else {
      $("gpuGauges").hidden = false;
      setSpecs(g);
      ensureKpis();
      const ug = $("gpuGauge");
      D.setSegments(ug, (g.usage ?? 0) / 100);
      D.setReadout(ug, g.usage ?? "—", "%", g.pstate >= 0 ? `état P${g.pstate}` : "");
      const slow = g.thresholds?.slowdown || 95;
      const tg = $("gpuTempGauge");
      D.setSegments(tg, (g.temp ?? 0) / slow);
      tg.style.setProperty("--lvl", heatAt(g.temp ?? 30, slow));
      D.setReadout(tg, g.temp ?? "—", "°C", s.hotspot != null ? `hotspot ${fmtTemp(s.hotspot)}` : `seuil ${slow} °C`);
      const vf = g.vram_total ? g.vram_used / g.vram_total : 0;
      const vg = $("gpuVramGauge");
      D.setSegments(vg, vf);
      D.setReadout(vg, Math.round(vf * 100), "%", vramPair(g.vram_used, g.vram_total));
      const power = powerOf(g, s);
      const fourth = $("gpuClockGauge");
      if (power != null && g.power_limit_w) {
        $("gpuFourthCap").textContent = "Puissance";
        D.setSegments(fourth, power / g.power_limit_w);
        D.setReadout(fourth, Math.round(power), "W", `limite ${fmtW(g.power_limit_w)}`);
      } else {
        const max = g.max_clocks?.graphics || g.clocks.graphics || 1;
        $("gpuFourthCap").textContent = "Fréquence";
        D.setSegments(fourth, g.clocks.graphics / max);
        D.setReadout(fourth, (g.clocks.graphics / 1000).toFixed(2).replace(".", ","), "GHz", `max ${fmtMHz(max)}`);
      }
      D.drawChart($("gpuChart"), [
        { data: hist.usage, color: cssVar("--gpu-c") },
        { data: hist.vram, color: cssVar("--gpu-k") },
        { data: hist.temp, color: cssVar("--temp-c") },
      ], { history: HISTORY });
      setKpi("memclk", g.clocks.memory ? fmtMHz(g.clocks.memory) : "—");
      setKpi("memctrl", g.mem_ctrl != null ? fmtPct(g.mem_ctrl) : "—");
      setKpi("fan", fanText(g, s));
      setKpi("volt", fmtVolt(s.voltage));
      setKpi("rx", s.pcie_rx != null ? fmtRate(s.pcie_rx) : "—");
      setKpi("tx", s.pcie_tx != null ? fmtRate(s.pcie_tx) : "—");
      setKpi("enc", g.encoder != null ? fmtPct(g.encoder) : "—");
      setKpi("dec", g.decoder != null ? fmtPct(g.decoder) : "—");
      setKpi("memtemp", fmtTemp(s.mem_junction));
      setKpi("energy", fmtWh(g.energy_wh));
      renderThrottle(g.throttle || []);
    }
    if (res.gpu?.engines) renderEngines(res.gpu.engines);
    if (res.gpu?.procs) renderProcs(res.gpu.procs);
  }

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => visible && last && render(last));
  D.gpu = { update, setVisible };
})();

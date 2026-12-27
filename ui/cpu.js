/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* CPU tab: usage / frequency gauges, 60 s history, per-core grid, specs, top processes. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, esc, fmtBytes, fmtNum, fmtPct, fmtMHz, fmtDuration, colorAt, cssVar } = D;

  const HISTORY = 60;
  const MIN_GROUP_PX = 118;
  const CPU_TEMP_MAX = 95;
  const hist = { total: [], kernel: [], temp: [] };
  let info = null;
  let peakMhz = 0;
  let visible = false;
  let setKpi = null;
  let coreEls = new Map();
  let last = null;
  let lastProcs = [];
  let armedPid = 0;
  let armedTimer = 0;

  for (const id of ["cpuGauge", "cpuFreqGauge", "cpuTempGauge"]) $(id).innerHTML = D.gaugeMarkup();

  /** LibreHardwareMonitor Tctl/Tdie first, ACPI thermal zone as fallback. */
  const cpuTemp = (res) => res.sensors?.cpu?.temp ?? res.cpu?.temp ?? null;

  function maxMhz(cur) {
    peakMhz = Math.max(peakMhz, cur.mhz);
    const smbios = info?.cpu.max_mhz || 0;
    return Math.max(smbios, peakMhz, (cur.nominal_mhz || 1000) * 1.2);
  }

  function setInfo(res) {
    info = res;
    const c = res.cpu;
    $("cpuName").textContent = D.engineText(c.name);
    const cores = c.hybrid
      ? D.t("coresHybrid", { n: c.cores, p: c.p_cores, e: c.e_cores })
      : D.t("coresWord", { n: c.cores });
    $("cpuMeta").textContent = [cores, `${c.threads} threads`, c.socket && `Socket ${c.socket}`].filter(Boolean).join(" · ");
    D.specList($("cpuSpecs"), [
      [D.t("specVendor"), c.vendor],
      [D.t("specId"), c.identifier.replace(/^AMD64 |^Intel64 /, "")],
      [D.t("specSocket"), c.socket],
      [D.t("specCores"), `${c.cores} / ${c.threads}`],
      [D.t("specBase"), c.base_mhz ? fmtMHz(c.base_mhz) : ""],
      [D.t("specMax"), c.max_mhz ? fmtMHz(c.max_mhz) : ""],
      [D.t("specBus"), c.bus_mhz ? `${c.bus_mhz} MHz` : ""],
      [D.t("specNuma"), `${c.packages} / ${c.numa}`],
    ]);
    D.specList($("cpuCaches"), c.caches.map((k) => [k.name, D.engineText(k.label)]));
    $("cpuFeatures").innerHTML = c.features
      .map((f) => `<span class="feat${f.on ? " on" : ""}" title="${f.on ? D.t("featOn") : D.t("featOff")}">${esc(D.engineText(f.name))}</span>`)
      .join("");
    const b = res.board || {};
    const bios = res.bios || {};
    D.specList($("cpuBoard"), [
      [D.t("specBoard"), b.product],
      [D.t("specMaker"), b.manufacturer],
      [D.t("specBios"), [bios.vendor, bios.version].filter(Boolean).join(" · ")],
      [D.t("specBiosDate"), bios.date],
    ]);
    buildCores();
  }

  function buildCores() {
    const grid = $("cpuCores");
    const logical = info?.cpu.logical || {};
    const byCore = new Map();
    for (const [id, l] of Object.entries(logical)) {
      if (!byCore.has(l.core)) byCore.set(l.core, { kind: l.kind, ids: [] });
      byCore.get(l.core).ids.push(Number(id));
    }
    if (!byCore.size) return;
    grid.innerHTML = [...byCore.entries()]
      .sort((a, b) => a[0] - b[0])
      .map(([core, g]) =>
        `<div class="core-group${g.kind ? ` kind-${esc(g.kind.toLowerCase())}` : ""}">` +
        `<div class="core-head">${esc(D.t("coreHead", { n: core }))}${g.kind ? ` <em>${esc(g.kind)}</em>` : ""}</div>` +
        `<div class="core-threads">${g.ids.sort((a, b) => a - b).map((id) =>
          `<div class="core" data-id="${esc(id)}"><div class="core-fill"></div><b>—</b><span>CPU ${esc(id)}</span><small></small></div>`
        ).join("")}</div></div>`
      )
      .join("");
    coreEls = new Map([...grid.querySelectorAll(".core")].map((el) => [Number(el.dataset.id), el]));
    layoutCores();
    const c = info.cpu;
    $("cpuCoresMeta").textContent = c.hybrid
      ? D.t("coreMetaHybrid", { p: c.p_cores, e: c.e_cores })
      : D.t("coreMeta", { n: c.threads });
  }

  /** Even rows: the widest divisor of the core-group count that fits at ≥ MIN_GROUP_PX per group. */
  function layoutCores() {
    const grid = $("cpuCores");
    const groups = grid.querySelectorAll(".core-group").length;
    const width = grid.clientWidth;
    if (!groups || !width) return;
    const fit = Math.max(1, Math.floor((width + 8) / (MIN_GROUP_PX + 8)));
    let cols = 1;
    for (let n = 1; n <= Math.min(groups, fit); n++) if (groups % n === 0) cols = n;
    if (cols < Math.min(groups, fit) / 2) cols = Math.min(groups, fit);
    grid.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
  }

  function renderCores(cores) {
    if (!coreEls.size) {
      $("cpuCores").innerHTML = cores
        .map((k) => `<div class="core" data-id="${esc(k.id)}"><div class="core-fill"></div><b>—</b><span>CPU ${esc(k.id)}</span><small></small></div>`)
        .join("");
      coreEls = new Map([...$("cpuCores").querySelectorAll(".core")].map((el) => [Number(el.dataset.id), el]));
    }
    for (const k of cores) {
      const el = coreEls.get(k.id);
      if (!el) continue;
      el.style.setProperty("--c", colorAt(k.usage / 100));
      el.style.setProperty("--f", `${k.usage.toFixed(1)}%`);
      el.querySelector("b").textContent = `${Math.round(k.usage)}%`;
      el.querySelector("small").textContent = [k.mhz ? fmtMHz(k.mhz) : "", k.temp != null ? `${Math.round(k.temp)} °C` : ""].filter(Boolean).join(" · ");
      el.classList.toggle("is-hot", k.usage >= 85);
    }
  }

  function killButton(p) {
    if (p.protected) {
      return `<button type="button" class="cx-kill" disabled title="${esc(D.t("killProtected"))}">${esc(D.t("kill"))}</button>`;
    }
    const armed = armedPid === p.pid;
    return (
      `<button type="button" class="cx-kill${armed ? " is-armed" : ""}" data-pid="${esc(p.pid)}" data-name="${esc(p.name)}"` +
      ` title="${esc(D.t("killTitle", { name: p.name, pid: p.pid }))}">${esc(armed ? D.t("confirm") : D.t("kill"))}</button>`
    );
  }

  function renderProcs(list) {
    lastProcs = list;
    $("cpuProcs").innerHTML = list
      .map((p) =>
        `<tr><td>${esc(p.name)}</td><td class="mono num">${esc(p.pid)}</td>` +
        `<td class="bar-cell"><div class="mini-bar"><i style="width:${Math.min(100, p.cpu * 4).toFixed(1)}%;--c:${colorAt(p.cpu / 25)}"></i></div><span class="mono">${fmtPct(p.cpu, 1)}</span></td>` +
        `<td class="mono num">${fmtBytes(p.private_ws)}</td><td class="mono num">${esc(fmtNum(p.threads))}</td><td class="mono num">${esc(fmtNum(p.handles))}</td>` +
        `<td>${killButton(p)}</td></tr>`
      )
      .join("") || '<tr><td colspan="7" class="muted">—</td></tr>';
  }

  async function onKillClick(btn) {
    const pid = Number(btn.dataset.pid);
    if (armedPid !== pid) {
      armedPid = pid;
      clearTimeout(armedTimer);
      armedTimer = setTimeout(() => { armedPid = 0; renderProcs(lastProcs); }, 3000);
      renderProcs(lastProcs);
      return;
    }
    armedPid = 0;
    clearTimeout(armedTimer);
    btn.disabled = true;
    const res = await D.api().kill_process(pid, btn.dataset.name);
    if (res && res.ok) {
      D.toast(D.t("killed", { name: btn.dataset.name, pid }), "remove");
      lastProcs = lastProcs.filter((p) => p.pid !== pid);
      renderProcs(lastProcs);
    } else {
      D.toast(D.t("killFail", { err: D.engineText(res?.error) || D.t("err") }), "remove");
      btn.disabled = false;
    }
  }

  $("cpuProcs").addEventListener("click", (e) => {
    const btn = e.target.closest(".cx-kill");
    if (btn && !btn.disabled) onKillClick(btn);
  });

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("cpuKpis"), [
      { id: "procs", i18n: "kpiProc", color: "#7c6cff" },
      { id: "threads", i18n: "kpiThreads", color: "#3fb8ff" },
      { id: "handles", i18n: "kpiHandles", color: "#2fd6b5" },
      { id: "ctx", i18n: "kpiCtx", color: "#f0b446" },
      { id: "intr", i18n: "kpiIntr", color: "#ff6e3c" },
      { id: "sys", i18n: "kpiSys", color: "#b06bff" },
      { id: "power", i18n: "kpiPkg", color: "#ff2d55" },
      { id: "vcore", i18n: "kpiVcore", color: "#6a9bb8" },
    ]);
  }

  function update(res) {
    const c = res.cpu;
    if (!c || !c.ok) return;
    last = res;
    hist.total.push(c.usage);
    hist.kernel.push(Math.min(c.kernel, c.usage));
    hist.temp.push(cpuTemp(res));
    for (const k of Object.keys(hist)) if (hist[k].length > HISTORY) hist[k].shift();
    const peak = Math.max(...hist.total);
    const avg = hist.total.reduce((s, v) => s + v, 0) / hist.total.length;

    $("cpuSideUsage").textContent = fmtPct(c.usage);
    $("cpuSideFreq").textContent = c.mhz ? fmtMHz(c.mhz) : "—";
    $("cpuSideTemp").textContent = D.fmtTemp(cpuTemp(res));
    $("cpuSidePeak").textContent = fmtPct(peak);
    $("cpuSideAvg").textContent = fmtPct(avg);
    $("cpuSideProcs").textContent = fmtNum(c.processes);
    $("cpuSideUptime").textContent = fmtDuration(c.uptime_s);
    if (!visible) return;
    render(res);
  }

  function render(res) {
    const c = res.cpu;
    ensureKpis();
    const g = $("cpuGauge");
    D.setSegments(g, c.usage / 100);
    D.setReadout(g, Math.round(c.usage), "%", D.t("kernelOf", { n: fmtPct(Math.min(c.kernel, c.usage)) }));
    const fg = $("cpuFreqGauge");
    const top = maxMhz(c);
    D.setSegments(fg, c.mhz / top);
    const ghz = D.numFixed(c.mhz / 1000, 2);
    D.setReadout(fg, ghz, "GHz", D.t("baseOf", { n: fmtMHz(info?.cpu.base_mhz || c.nominal_mhz) }));
    D.drawChart($("cpuChart"), [
      { data: hist.total, color: cssVar("--cpu-c") },
      { data: hist.kernel, color: cssVar("--cpu-k") },
      { data: hist.temp, color: cssVar("--temp-c") },
    ], { history: HISTORY });
    setKpi("procs", fmtNum(c.processes));
    setKpi("threads", fmtNum(c.threads));
    setKpi("handles", fmtNum(c.handles));
    setKpi("ctx", fmtNum(c.ctx));
    setKpi("intr", fmtNum(c.intr));
    setKpi("sys", fmtNum(c.syscalls));
    const s = res.sensors?.cpu || {};
    setKpi("power", s.power != null ? `${D.numFixed(s.power, 1)} W` : "—");
    setKpi("vcore", D.fmtVolt(s.vcore));
    renderTemp(res);
    const coreTemps = new Map((res.sensors?.cpu?.cores || []).map((k) => [k.n, k.temp]));
    const logical = info?.cpu.logical || {};
    renderCores(c.cores.map((k) => ({ ...k, temp: coreTemps.get((logical[k.id]?.core ?? -2) + 1) })));
    if (res.top_cpu) renderProcs(res.top_cpu);
  }

  function renderTemp(res) {
    const temp = cpuTemp(res);
    const s = res.sensors?.cpu || {};
    $("cpuTempFig").hidden = temp == null;
    $("cpuGauges").classList.toggle("is-trio", temp != null);
    if (temp == null) return;
    const tg = $("cpuTempGauge");
    D.setSegments(tg, temp / CPU_TEMP_MAX);
    tg.style.setProperty("--lvl", D.heatAt(temp, CPU_TEMP_MAX));
    const ccds = (s.ccds || []).map((k) => `${k.name} ${D.fmtTemp(k.temp)}`).join(" · ");
    D.setReadout(tg, Math.round(temp), "°C", ccds || (s.temp_max ? `max ${D.fmtTemp(s.temp_max)}` : ""));
  }

  function setVisible(on) {
    visible = on;
    if (on) layoutCores();
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => {
    if (!visible) return;
    layoutCores();
    if (last) render(last);
  });
  document.addEventListener("dash:lang", () => {
    if (info) setInfo(info);
    if (lastProcs.length) renderProcs(lastProcs);
    if (visible && last) render(last);
  });
  D.cpu = { setInfo, update, setVisible };
})();

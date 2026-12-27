/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* RAM tab: used / commit gauges, 60 s history, physical composition, DIMM modules, page files, top processes. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, esc, fmtBytes, fmtNum, fmtPct, colorAt, cssVar, safeColor } = D;

  const HISTORY = 60;
  const COMPOSITION = [
    { key: "in_use", i18n: "memInUse", hint: "memInUseHint", color: "#b06bff" },
    { key: "modified", i18n: "memModified", hint: "memModifiedHint", color: "#f0b446" },
    { key: "standby", i18n: "memStandby", hint: "memStandbyHint", color: "#3fb8ff" },
    { key: "free", i18n: "memFree", hint: "memFreeHint", color: "#2fd6b5" },
    { key: "reserved", i18n: "memReserved", hint: "memReservedHint", color: "#5a5f6b" },
  ];

  const hist = { used: [], commit: [] };
  let info = null;
  let visible = false;
  let setKpi = null;
  let last = null;

  for (const id of ["memGauge", "memCommitGauge"]) $(id).innerHTML = D.gaugeMarkup();

  const cached = (m) => m.composition.standby + m.composition.modified;

  function fmtPair(a, b) {
    const [na, ua] = fmtBytes(a).split(" ");
    const [nb, ub] = fmtBytes(b).split(" ");
    return ua === ub ? `${na} / ${nb} ${ub}` : `${na} ${ua} / ${nb} ${ub}`;
  }

  function setInfo(res) {
    info = res;
    const mods = (res.memory?.modules || []).filter((m) => m.size_mb > 0);
    const slots = res.memory?.slots || 0;
    const types = [...new Set(mods.map((m) => m.type).filter(Boolean))].join("/");
    const speed = Math.max(0, ...mods.map((m) => m.configured || m.speed));
    const total = mods.reduce((s, m) => s + m.size_mb, 0);
    $("memMeta").textContent = [
      total ? D.t("gb", { n: Math.round(total / 1024) }) : "",
      types,
      speed ? `${speed} MT/s` : "",
      slots ? D.t("slotsWord", { n: `${mods.length}/${slots}` }) : "",
      mods.length >= 2 ? (mods.length % 2 === 0 ? D.t("dual") : "") : mods.length === 1 ? D.t("single") : "",
    ].filter(Boolean).join(" · ") || D.t("memPhysical");
    $("memSlotsMeta").textContent = slots ? D.t("slotsMeta", { n: mods.length, slots, max: fmtBytes(res.memory.max_bytes) }) : "";
    renderModules(res.memory?.modules || [], slots);
    const rated = Math.max(0, ...mods.map((m) => m.rated || 0));
    const hint = $("memHint");
    hint.hidden = !(rated && speed && rated > speed + 100);
    if (!hint.hidden) {
      hint.textContent = D.t("xmp", { rated, speed });
    }
  }

  function renderModules(modules, slots) {
    const filled = modules.filter((m) => m.size_mb > 0);
    const empty = Math.max(0, slots - filled.length);
    const cards = filled.map((m) => {
      const speed = m.configured || m.speed;
      const title = [m.bank, m.slot].filter(Boolean).join(" · ") || D.t("slot");
      return (
        '<article class="dimm">' +
        `<div class="dimm-chip" aria-hidden="true">${"<i></i>".repeat(8)}</div>` +
        `<div class="dimm-head"><strong>${esc(D.t("gb", { n: Math.round(m.size_mb / 1024) }))}</strong><span>${esc(m.type)} ${esc(D.engineText(m.form))}</span></div>` +
        `<p class="dimm-slot">${esc(title)}</p>` +
        '<dl class="spec-list compact">' +
        `<div><dt>${esc(D.t("speed"))}</dt><dd>${speed ? `${esc(speed)} MT/s` : "—"}${m.rated ? ` <em class="warn">/ ${esc(m.rated)}</em>` : ""}</dd></div>` +
        `<div><dt>${esc(D.t("brand"))}</dt><dd>${esc(m.manufacturer || "—")}</dd></div>` +
        `<div><dt>${esc(D.t("part"))}</dt><dd>${esc(m.part || "—")}</dd></div>` +
        `<div><dt>${esc(D.t("ranks"))}</dt><dd>${esc(m.rank || "—")}</dd></div>` +
        `<div><dt>${esc(D.t("voltage"))}</dt><dd>${m.voltage_mv ? `${D.numFixed(m.voltage_mv / 1000, 2)} V` : "—"}</dd></div>` +
        `<div><dt>${esc(D.t("width"))}</dt><dd>${m.data_width ? esc(D.t("bits", { n: m.data_width })) : "—"}</dd></div>` +
        `<div><dt>${esc(D.t("temp"))}</dt><dd data-dimm-temp>—</dd></div>` +
        "</dl></article>"
      );
    });
    for (let i = 0; i < empty; i++) cards.push(`<article class="dimm is-empty"><p>${esc(D.t("slotEmpty"))}</p></article>`);
    $("memModules").innerHTML = cards.join("") || `<p class="muted">${esc(D.t("noSmbios"))}</p>`;
  }

  function renderComposition(m) {
    const total = m.installed || m.total;
    const parts = COMPOSITION.map((c) => ({
      ...c,
      label: D.t(c.i18n),
      hint: D.t(c.hint),
      value: m.composition[c.key] || 0,
    })).filter((c) => c.value > 0);
    $("memBar").innerHTML = parts
      .map((c) => `<i style="flex:${Number(c.value) || 0};--c:${esc(safeColor(c.color))}" title="${esc(c.label)} : ${fmtBytes(c.value)}"></i>`)
      .join("");
    $("memLegend").innerHTML = parts
      .map((c) =>
        `<li style="--c:${esc(safeColor(c.color))}" title="${esc(c.hint)}"><i></i><span>${esc(c.label)}</span>` +
        `<b>${fmtBytes(c.value)}</b><small>${fmtPct((c.value / total) * 100, 1)}</small></li>`
      )
      .join("");
  }

  function renderPagefiles(list) {
    $("memPagefiles").innerHTML = list.length
      ? list
          .map((p) => {
            const f = p.total ? p.used / p.total : 0;
            return (
              '<div class="pagefile">' +
              `<div class="top-row"><span class="top-label"><b>${esc(p.name)}</b></span><span class="top-meta">${fmtBytes(p.used)} / ${fmtBytes(p.total)}</span></div>` +
              `<div class="top-bar"><i style="width:${(f * 100).toFixed(1)}%;--c:${colorAt(f)}"></i></div>` +
              `<small class="muted">${esc(D.t("pagePeak", { n: fmtBytes(p.peak) }))}</small></div>`
            );
          })
          .join("")
      : `<p class="muted">${esc(D.t("noPage"))}</p>`;
  }

  function renderProcs(list, total) {
    const top = Math.max(1, ...list.map((p) => p.private_ws));
    $("memProcs").innerHTML = list
      .map((p) =>
        `<tr><td>${esc(p.name)}</td><td class="mono num">${esc(p.pid)}</td>` +
        `<td class="bar-cell"><div class="mini-bar"><i style="width:${((p.private_ws / top) * 100).toFixed(1)}%;--c:${colorAt(0.55 + (p.private_ws / top) * 0.3)}"></i></div><span class="mono">${fmtBytes(p.private_ws)}</span></td>` +
        `<td class="mono num">${fmtBytes(p.working_set)}</td><td class="mono num">${fmtPct((p.private_ws / total) * 100, 1)}</td></tr>`
      )
      .join("") || '<tr><td colspan="5" class="muted">—</td></tr>';
  }

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("memKpis"), [
      { id: "avail", i18n: "kpiAvail", color: "#2fd6b5" },
      { id: "commit", i18n: "kpiCommit", color: "#3fb8ff" },
      { id: "cache", i18n: "kpiCache", color: "#6a9bb8" },
      { id: "paged", i18n: "kpiPaged", color: "#7c6cff" },
      { id: "nonpaged", i18n: "kpiNonpaged", color: "#f0b446" },
      { id: "compressed", i18n: "kpiCompressed", color: "#ff6e3c" },
      { id: "pages", i18n: "kpiPages", color: "#ff2d55" },
      { id: "faults", i18n: "kpiFaults", color: "#a3a9b5" },
    ]);
  }

  function update(res) {
    const m = res.mem;
    if (!m || !m.ok) return;
    last = res;
    hist.used.push((m.used / m.total) * 100);
    hist.commit.push(m.commit_limit ? (m.commit / m.commit_limit) * 100 : 0);
    for (const k of Object.keys(hist)) if (hist[k].length > HISTORY) hist[k].shift();

    $("memSideUsed").textContent = fmtBytes(m.used);
    $("memSideOf").textContent = D.t("ofTotal", { n: fmtBytes(m.total) });
    $("memSideAvail").textContent = fmtBytes(m.available);
    $("memSideLoad").textContent = fmtPct(m.load);
    $("memSideCommit").textContent = fmtBytes(m.commit);
    $("memSideCache").textContent = fmtBytes(cached(m));
    renderTemps(res.sensors);
    if (visible) render(res);
  }

  /** DIMM thermal sensors (SPD TS) are optional: most consumer DDR4 sticks have none. */
  function renderTemps(s) {
    const temps = s?.memory?.temps || [];
    const ready = s?.status === "ready" && s.memory?.dimms > 0;
    const fallback = ready ? D.t("noSensor") : "—";
    $("memSideTemp").textContent = temps.length ? D.fmtTemp(Math.max(...temps.map((t) => t.temp))) : fallback;
    document.querySelectorAll("[data-dimm-temp]").forEach((el, i) => {
      const t = temps[i]?.temp;
      el.textContent = t != null ? D.fmtTemp(t) : fallback;
      el.title = t == null && ready ? D.t("noDimmSensor") : "";
    });
  }

  function render(res) {
    const m = res.mem;
    ensureKpis();
    const used = m.used / m.total;
    const g = $("memGauge");
    D.setSegments(g, used);
    D.setReadout(g, Math.round(used * 100), "%", fmtPair(m.used, m.total));
    const commit = m.commit_limit ? m.commit / m.commit_limit : 0;
    const cg = $("memCommitGauge");
    D.setSegments(cg, commit);
    D.setReadout(cg, Math.round(commit * 100), "%", fmtPair(m.commit, m.commit_limit));
    D.drawChart($("memChart"), [
      { data: hist.used, color: cssVar("--mem-c") },
      { data: hist.commit, color: cssVar("--mem-k") },
    ], { history: HISTORY });
    renderComposition(m);
    setKpi("avail", fmtBytes(m.available));
    setKpi("commit", fmtBytes(m.commit));
    setKpi("cache", fmtBytes(cached(m)));
    setKpi("paged", fmtBytes(m.pool_paged));
    setKpi("nonpaged", fmtBytes(m.pool_nonpaged));
    setKpi("compressed", m.compressed == null ? D.t("compressionOff") : fmtBytes(m.compressed));
    setKpi("pages", fmtNum(m.pages_sec));
    setKpi("faults", fmtNum(m.faults_sec));
    renderPagefiles(m.pagefiles || []);
    if (res.top_mem) renderProcs(res.top_mem, m.total);
  }

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => visible && last && render(last));
  document.addEventListener("dash:lang", () => {
    if (info) setInfo(info);
    if (visible && last) render(last);
    else if (last) renderTemps(last.sensors);
  });
  D.memory = { setInfo, update, setVisible };
})();

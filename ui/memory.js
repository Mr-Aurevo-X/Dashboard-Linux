/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* RAM tab: used / commit gauges, 60 s history, physical composition, DIMM modules, page files, top processes. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, esc, fmtBytes, fmtNum, fmtPct, colorAt, cssVar } = D;

  const HISTORY = 60;
  const COMPOSITION = [
    { key: "in_use", label: "Utilisée", color: "#b06bff", hint: "Mémoire occupée par les processus, les pilotes et le système." },
    { key: "modified", label: "Modifiée", color: "#f0b446", hint: "Pages à écrire sur le disque avant de pouvoir être réutilisées." },
    { key: "standby", label: "En attente", color: "#3fb8ff", hint: "Cache de données récentes, libéré instantanément si besoin." },
    { key: "free", label: "Libre", color: "#2fd6b5", hint: "Mémoire vide, immédiatement disponible." },
    { key: "reserved", label: "Réservée matériel", color: "#5a5f6b", hint: "Réservée par le BIOS, l'iGPU ou des périphériques." },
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
      total ? `${Math.round(total / 1024)} Go` : "",
      types,
      speed ? `${speed} MT/s` : "",
      slots ? `${mods.length}/${slots} emplacements` : "",
      mods.length >= 2 ? (mods.length % 2 === 0 ? "double canal" : "") : mods.length === 1 ? "simple canal" : "",
    ].filter(Boolean).join(" · ") || "Mémoire physique";
    $("memSlotsMeta").textContent = slots ? `${mods.length} / ${slots} occupés · max ${fmtBytes(res.memory.max_bytes)}` : "";
    renderModules(res.memory?.modules || [], slots);
    const rated = Math.max(0, ...mods.map((m) => m.rated || 0));
    const hint = $("memHint");
    hint.hidden = !(rated && speed && rated > speed + 100);
    if (!hint.hidden) {
      hint.textContent =
        `Tes barrettes sont prévues pour ${rated} MT/s mais tournent à ${speed} MT/s : ` +
        "le profil XMP / DOCP / EXPO n'est probablement pas activé dans le BIOS.";
    }
  }

  function renderModules(modules, slots) {
    const filled = modules.filter((m) => m.size_mb > 0);
    const empty = Math.max(0, slots - filled.length);
    const cards = filled.map((m) => {
      const speed = m.configured || m.speed;
      const title = [m.bank, m.slot].filter(Boolean).join(" · ") || "Emplacement";
      return (
        '<article class="dimm">' +
        `<div class="dimm-chip" aria-hidden="true">${"<i></i>".repeat(8)}</div>` +
        `<div class="dimm-head"><strong>${esc(Math.round(m.size_mb / 1024))} Go</strong><span>${esc(m.type)} ${esc(m.form)}</span></div>` +
        `<p class="dimm-slot">${esc(title)}</p>` +
        '<dl class="spec-list compact">' +
        `<div><dt>Vitesse</dt><dd>${speed ? `${speed} MT/s` : "—"}${m.rated ? ` <em class="warn">/ ${m.rated}</em>` : ""}</dd></div>` +
        `<div><dt>Marque</dt><dd>${esc(m.manufacturer || "—")}</dd></div>` +
        `<div><dt>Référence</dt><dd>${esc(m.part || "—")}</dd></div>` +
        `<div><dt>Rangs</dt><dd>${m.rank || "—"}</dd></div>` +
        `<div><dt>Tension</dt><dd>${m.voltage_mv ? `${(m.voltage_mv / 1000).toFixed(2).replace(".", ",")} V` : "—"}</dd></div>` +
        `<div><dt>Largeur</dt><dd>${m.data_width ? `${m.data_width} bits` : "—"}</dd></div>` +
        '<div><dt>Température</dt><dd data-dimm-temp>—</dd></div>' +
        "</dl></article>"
      );
    });
    for (let i = 0; i < empty; i++) cards.push('<article class="dimm is-empty"><p>Emplacement libre</p></article>');
    $("memModules").innerHTML = cards.join("") || '<p class="muted">Informations SMBIOS indisponibles (udev).</p>';
  }

  function renderComposition(m) {
    const total = m.installed || m.total;
    const parts = COMPOSITION.map((c) => ({ ...c, value: m.composition[c.key] || 0 })).filter((c) => c.value > 0);
    $("memBar").innerHTML = parts
      .map((c) => `<i style="flex:${c.value};--c:${c.color}" title="${esc(c.label)} : ${fmtBytes(c.value)}"></i>`)
      .join("");
    $("memLegend").innerHTML = parts
      .map((c) =>
        `<li style="--c:${c.color}" title="${esc(c.hint)}"><i></i><span>${esc(c.label)}</span>` +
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
              `<small class="muted">Pic : ${fmtBytes(p.peak)}</small></div>`
            );
          })
          .join("")
      : '<p class="muted">Aucun fichier d\'échange.</p>';
  }

  function renderProcs(list, total) {
    const top = Math.max(1, ...list.map((p) => p.private_ws));
    $("memProcs").innerHTML = list
      .map((p) =>
        `<tr><td>${esc(p.name)}</td><td class="mono num">${p.pid}</td>` +
        `<td class="bar-cell"><div class="mini-bar"><i style="width:${((p.private_ws / top) * 100).toFixed(1)}%;--c:${colorAt(0.55 + (p.private_ws / top) * 0.3)}"></i></div><span class="mono">${fmtBytes(p.private_ws)}</span></td>` +
        `<td class="mono num">${fmtBytes(p.working_set)}</td><td class="mono num">${fmtPct((p.private_ws / total) * 100, 1)}</td></tr>`
      )
      .join("") || '<tr><td colspan="5" class="muted">—</td></tr>';
  }

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("memKpis"), [
      { id: "avail", label: "Disponible", color: "#2fd6b5" },
      { id: "commit", label: "Validée", color: "#3fb8ff" },
      { id: "cache", label: "En cache", color: "#6a9bb8" },
      { id: "paged", label: "Slab récupérable", color: "#7c6cff" },
      { id: "nonpaged", label: "Noyau non récupérable", color: "#f0b446" },
      { id: "compressed", label: "Compressée (zram)", color: "#ff6e3c" },
      { id: "pages", label: "Pages/s", color: "#ff2d55" },
      { id: "faults", label: "Défauts de page/s", color: "#a3a9b5" },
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
    $("memSideOf").textContent = `sur ${fmtBytes(m.total)}`;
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
    const fallback = ready ? "sans capteur" : "—";
    $("memSideTemp").textContent = temps.length ? D.fmtTemp(Math.max(...temps.map((t) => t.temp))) : fallback;
    document.querySelectorAll("[data-dimm-temp]").forEach((el, i) => {
      const t = temps[i]?.temp;
      el.textContent = t != null ? D.fmtTemp(t) : fallback;
      el.title = t == null && ready ? "Ces barrettes n'embarquent pas de sonde thermique (SPD sans TS)." : "";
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
    setKpi("compressed", m.compressed == null ? "désactivée" : fmtBytes(m.compressed));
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
  D.memory = { setInfo, update, setVisible };
})();

/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Storage tab: volume gauges, temperature, disk I/O. */
(function () {
  "use strict";

  const { $, api, fmtBytes, fmtNum, colorAt, gaugeMarkup, setSegments, setReadout, toast } = window.Dash;

  const KIND_LABEL = {
    fixed: "Interne",
    removable: "Amovible",
    network: "Réseau",
    optical: "Optique",
    ram: "RAM",
  };
  const PREF_KEY = "dashboard.refreshMs";
  const IO_MS = 1000;
  const IO_ACTIVE = 32 * 1024;
  const TEMP_WARN = 55;
  const TEMP_CRIT = 70;

  const grid = $("driveGrid");
  const cards = new Map();
  let timer = 0;
  let inFlight = false;
  let ioInFlight = false;
  let firstLoad = true;

  function ioMarkup() {
    return (
      '<div class="io">' +
      '<span class="io-r"><i aria-hidden="true"></i>Lect. <b>0 o/s</b></span>' +
      '<span class="io-w"><i aria-hidden="true"></i>Écr. <b>0 o/s</b></span>' +
      "</div>"
    );
  }

  function setIo(root, io) {
    const r = (io && io.read) || 0;
    const w = (io && io.write) || 0;
    root.querySelector(".io-r b").textContent = `${fmtBytes(r)}/s`;
    root.querySelector(".io-w b").textContent = `${fmtBytes(w)}/s`;
    root.classList.toggle("is-reading", r >= IO_ACTIVE);
    root.classList.toggle("is-writing", w >= IO_ACTIVE);
  }

  function setTemp(el, t) {
    el.hidden = !t;
    if (!t) return;
    const crit = t.critical ? Math.min(t.critical, t.warning || t.critical) : TEMP_CRIT;
    const warn = t.warning ? Math.min(TEMP_WARN, t.warning - 10) : TEMP_WARN;
    el.className = `temp ${t.celsius >= crit ? "lvl-crit" : t.celsius >= warn ? "lvl-warn" : "lvl-ok"}`;
    el.textContent = `${t.celsius} °C`;
    el.title = t.warning ? `Alerte constructeur : ${t.warning} °C` : "Température SMART";
  }

  function setGauge(el, percent, sub) {
    const p = Math.max(0, Math.min(100, percent));
    setSegments(el, p / 100);
    setReadout(el, String(Math.round(p)), "%", sub);
  }

  function createCard(d) {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "drive";
    el.dataset.letter = d.letter;
    el.title = `Ouvrir ${d.root}`;
    el.innerHTML =
      '<div class="drive-head">' +
      '<span class="drive-letter"></span>' +
      '<div class="drive-name"><strong></strong><span></span></div>' +
      '<span class="chip"></span>' +
      "</div>" +
      `<div class="gauge">${gaugeMarkup()}</div>` +
      ioMarkup() +
      '<dl class="stats">' +
      '<div><dt>Utilisé</dt><dd data-k="used"></dd></div>' +
      '<div><dt>Libre</dt><dd data-k="free"></dd></div>' +
      '<div><dt>Total</dt><dd data-k="total"></dd></div>' +
      "</dl>" +
      '<div class="drive-health" hidden><span class="health-badge"></span><span class="health-detail"></span></div>';
    // Linux: mount points instead of drive letters; the badge keeps one glyph.
    el.querySelector(".drive-letter").textContent = d.root === "/" ? "/" : d.short.charAt(0).toUpperCase();
    el.addEventListener("click", () => {
      const a = api();
      if (a) a.open_drive(d.letter);
    });
    return el;
  }

  const HEALTH_LABEL = { good: "Bon", warn: "Attention", crit: "Critique" };

  /** SMART summary: remaining life, bytes written and hours; HDD adds reallocated / pending sectors. */
  function healthText(h, media) {
    const parts = [];
    if (h.life != null) parts.push(`vie ${h.life} %`);
    if (h.written) parts.push(`${fmtBytes(h.written)} écrits`);
    if (h.hours) parts.push(`${fmtNum(h.hours)} h`);
    if (media === "HDD" && h.reallocated != null) parts.push(`${fmtNum(h.reallocated)} réalloué${h.reallocated > 1 ? "s" : ""}`);
    if (media === "HDD" && h.pending) parts.push(`${fmtNum(h.pending)} en attente`);
    return parts.join(" · ");
  }

  function setHealth(el, h, media) {
    const row = el.querySelector(".drive-health");
    row.hidden = !h;
    if (!h) return;
    const badge = row.querySelector(".health-badge");
    badge.className = `health-badge lvl-${h.level}`;
    badge.textContent = HEALTH_LABEL[h.level] || "";
    row.querySelector(".health-detail").textContent = healthText(h, media);
    row.title = "Santé SMART du disque : vie restante, volume écrit, heures de fonctionnement";
  }

  function updateCard(el, d) {
    const name = d.label || (d.root === "/" ? "Système" : d.short) || KIND_LABEL[d.kind] || "Volume";
    el.querySelector(".drive-name strong").textContent = name;
    const sub = el.querySelector(".drive-name span");
    const rpm = d.rpm ? `${fmtNum(d.rpm)} tr/min` : "";
    sub.textContent = [d.fs, d.model, rpm].filter(Boolean).join(" · ") || "—";
    sub.title = sub.textContent + (rpm ? " (vitesse de rotation nominale)" : "");
    const chip = el.querySelector(".chip");
    chip.className = `chip ${d.kind} bus-${(d.bus || "").toLowerCase()}${d.media ? ` media-${d.media.toLowerCase()}` : ""}`;
    const media = d.media && d.bus !== "NVMe" ? d.media : "";
    chip.textContent = [d.bus || KIND_LABEL[d.kind] || d.kind, media].filter(Boolean).join(" · ");
    el.style.setProperty("--lvl", colorAt(d.percent / 100));
    setGauge(el.querySelector(".gauge"), d.percent, `${fmtBytes(d.free)} libres`);
    setTemp(el.querySelector(".temp"), d.temp);
    el.querySelector('[data-k="used"]').textContent = fmtBytes(d.used);
    el.querySelector('[data-k="free"]').textContent = fmtBytes(d.free);
    el.querySelector('[data-k="total"]').textContent = fmtBytes(d.total);
    setHealth(el, d.health, d.media);
  }

  function render(list) {
    const seen = new Set();
    list.forEach((d, idx) => {
      const key = `${d.letter}:${d.serial}`;
      seen.add(key);
      let el = cards.get(key);
      if (!el) {
        el = createCard(d);
        cards.set(key, el);
        if (!firstLoad) {
          el.classList.add("is-new");
          setTimeout(() => el.classList.remove("is-new"), 2500);
          toast(`${d.root} ${d.label || KIND_LABEL[d.kind] || ""} monté`, "add");
        }
      }
      if (grid.children[idx] !== el) grid.insertBefore(el, grid.children[idx] || null);
      updateCard(el, d);
    });

    for (const [key, el] of cards) {
      if (seen.has(key)) continue;
      cards.delete(key);
      toast(`${el.dataset.letter} démonté`, "remove");
      el.classList.add("is-leaving");
      setTimeout(() => el.remove(), 380);
    }

    const total = list.reduce((a, d) => a + d.total, 0);
    const free = list.reduce((a, d) => a + d.free, 0);
    const used = total - free;
    setGauge($("totalGauge"), total ? (used * 100) / total : 0, `${fmtBytes(free)} libres`);
    $("totUsed").textContent = fmtBytes(used);
    $("totFree").textContent = fmtBytes(free);
    $("totSize").textContent = fmtBytes(total);
    $("totCount").textContent = String(list.length);
    $("empty").hidden = list.length > 0;
    $("storageMeta").textContent =
      `${list.length} volume${list.length > 1 ? "s" : ""} · mis à jour ${new Date().toLocaleTimeString("fr-BE")}`;
    firstLoad = false;
  }

  async function refresh() {
    const a = api();
    if (inFlight || document.hidden || !a) return;
    inFlight = true;
    try {
      const res = await a.list_drives();
      $("liveBadge").classList.toggle("is-off", !res.ok);
      if (res.ok) render(res.drives || []);
    } catch (_) {
      $("liveBadge").classList.add("is-off");
    } finally {
      inFlight = false;
    }
  }

  async function refreshIo() {
    const a = api();
    if (ioInFlight || document.hidden || !a) return;
    ioInFlight = true;
    try {
      const res = await a.disk_io();
      if (!res || !res.ok) return;
      for (const el of cards.values()) setIo(el, res.io[el.dataset.letter]);
      setIo($("totIo"), res.io.TOTAL);
    } catch (_) {
      /* bridge busy — next tick */
    } finally {
      ioInFlight = false;
    }
  }

  function schedule() {
    clearInterval(timer);
    timer = setInterval(refresh, Number($("refreshSel").value) || 5000);
  }

  function boot() {
    $("totalGauge").innerHTML = gaugeMarkup();
    const saved = localStorage.getItem(PREF_KEY);
    if (saved && $("refreshSel").querySelector(`option[value="${saved}"]`)) $("refreshSel").value = saved;
    $("refreshSel").addEventListener("change", () => {
      localStorage.setItem(PREF_KEY, $("refreshSel").value);
      schedule();
      refresh();
    });
    setInterval(refreshIo, IO_MS);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    refresh();
    schedule();
  }

  window.Dash.storage = { boot };
})();

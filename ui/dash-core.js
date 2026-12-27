/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* Shared helpers: segmented gauge, formatting, toasts. Exposed as window.Dash. */
(function () {
  "use strict";

  const SEGMENTS = 36;
  const SWEEP = 270;
  const START_DEG = 135;
  const SCALE = [
    [0, [47, 214, 181]],
    [0.4, [63, 184, 255]],
    [0.68, [124, 108, 255]],
    [0.75, [240, 180, 70]],
    [0.88, [255, 110, 60]],
    [1, [255, 45, 85]],
  ];

  const $ = (id) => document.getElementById(id);

  function api() {
    return (window.pywebview && window.pywebview.api) || null;
  }

  function i18n() {
    return window.DashI18n || null;
  }

  function t(key, vars) {
    return i18n() ? i18n().t(key, vars) : key;
  }

  function engineText(text) {
    return i18n() ? i18n().engineText(text) : text;
  }

  function sep() {
    return i18n() && i18n().getLang() === "en" ? "." : ",";
  }

  function numFixed(n, digits) {
    return Number(n).toFixed(digits).replace(".", sep());
  }

  function byteUnits() {
    return i18n() && i18n().getLang() === "en"
      ? ["B", "KB", "MB", "GB", "TB", "PB"]
      : ["o", "Ko", "Mo", "Go", "To", "Po"];
  }

  function fmtUnits(n, base, units, decimalsUnder = 100) {
    let i = 0;
    let v = Number(n) || 0;
    while (v >= base && i < units.length - 1) {
      v /= base;
      i++;
    }
    const digits = v >= decimalsUnder || i === 0 ? 0 : 1;
    return `${numFixed(v, digits)} ${units[i]}`;
  }

  const fmtBytes = (n) => fmtUnits(n, 1024, byteUnits());
  const fmtBits = (n) => fmtUnits(n, 1000, ["b", "Kb", "Mb", "Gb", "Tb"]);

  function colorAt(f) {
    const t = Math.max(0, Math.min(1, f));
    for (let i = 1; i < SCALE.length; i++) {
      const [f1, c1] = SCALE[i];
      const [f0, c0] = SCALE[i - 1];
      if (t <= f1) {
        const k = (t - f0) / (f1 - f0 || 1);
        return `rgb(${c0.map((c, j) => Math.round(c + (c1[j] - c) * k)).join(",")})`;
      }
    }
    return `rgb(${SCALE[SCALE.length - 1][1].join(",")})`;
  }

  function polar(r, deg) {
    const a = (deg * Math.PI) / 180;
    return `${(60 + r * Math.cos(a)).toFixed(2)} ${(60 + r * Math.sin(a)).toFixed(2)}`;
  }

  const SEGMENTS_SVG = Array.from({ length: SEGMENTS }, (_, i) => {
    const deg = START_DEG + ((i + 0.5) * SWEEP) / SEGMENTS;
    return (
      `<path class="seg" d="M ${polar(45, deg)} L ${polar(56, deg)}" ` +
      `style="--c:${colorAt(i / (SEGMENTS - 1))};transition-delay:${i * 14}ms"/>`
    );
  }).join("");

  const INNER_ARC = `M ${polar(38, START_DEG)} A 38 38 0 1 1 ${polar(38, START_DEG + SWEEP)}`;

  function gaugeMarkup() {
    return (
      '<svg viewBox="0 0 120 120" aria-hidden="true">' +
      `<path class="inner" d="${INNER_ARC}"/>` +
      SEGMENTS_SVG +
      "</svg>" +
      '<div class="readout"><span class="pct">0<small>%</small></span><span class="sub"></span></div>' +
      '<span class="temp" hidden></span>'
    );
  }

  /** Light segments for fraction 0..1 and set --lvl; readout text is left to the caller. */
  function setSegments(el, fraction) {
    const f = Math.max(0, Math.min(1, fraction));
    const lit = f > 0 ? Math.max(1, Math.round(f * SEGMENTS)) : 0;
    el.style.setProperty("--lvl", colorAt(f));
    el.querySelectorAll(".seg").forEach((seg, i) => {
      seg.classList.toggle("on", i < lit);
      seg.classList.toggle("head", i === lit - 1);
    });
  }

  function setReadout(el, main, unit, sub) {
    const pct = el.querySelector(".pct");
    pct.textContent = main;
    const small = document.createElement("small");
    small.textContent = unit;
    pct.appendChild(small);
    el.querySelector(".sub").textContent = sub;
  }

  function toast(text, kind) {
    const t = document.createElement("div");
    t.className = `toast ${kind}`;
    t.textContent = text;
    $("toasts").appendChild(t);
    setTimeout(() => t.classList.add("is-out"), 3200);
    setTimeout(() => t.remove(), 3700);
  }

  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  const fmtNum = (n) =>
    new Intl.NumberFormat(i18n() ? i18n().locale() : "fr-FR", { maximumFractionDigits: 0 }).format(Math.round(Number(n) || 0));
  const fmtPct = (n, digits = 0) => `${numFixed(Number(n) || 0, digits)} %`;
  const fmtMHz = (mhz) => (mhz >= 1000 ? `${numFixed(mhz / 1000, 2)} GHz` : `${Math.round(mhz || 0)} MHz`);

  /** 30 °C → cool end of the scale, `hot` °C → red. */
  const heatAt = (celsius, hot = 90) => colorAt((Number(celsius) - 30) / (hot - 30));
  const fmtTemp = (c) => (c == null ? "—" : `${Math.round(c)} °C`);
  const fmtVolt = (v, digits = 3) => (v == null ? "—" : `${numFixed(v, digits)} V`);

  function fmtDuration(seconds) {
    const s = Math.max(0, Math.floor(seconds));
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (d) return `${d} ${t("dayShort")} ${h} ${t("hourShort")}`;
    if (h) return `${h} ${t("hourShort")} ${String(m).padStart(2, "0")}`;
    return `${m} ${t("minShort")}`;
  }

  /** Line chart over a fixed window; series = [{ data, color }], values in 0..max. */
  function drawChart(canvas, series, { history = 60, max = 100 } = {}) {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(255,255,255,0.05)";
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      const y = Math.round((h * i) / 4) + 0.5;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
    const step = w / (history - 1);
    const fill = (color) => {
      const g = ctx.createLinearGradient(0, 0, 0, h);
      g.addColorStop(0, `${color}40`);
      g.addColorStop(1, `${color}00`);
      return g;
    };
    for (const { data, color } of series) {
      if (data.length < 2) continue;
      const x0 = w - (data.length - 1) * step;
      const yOf = (v) => h - (Math.min(v, max) / max) * (h - 4) - 2;
      let run = [];
      const runs = [];
      data.forEach((v, i) => {
        if (v == null || Number.isNaN(v)) { if (run.length) runs.push(run); run = []; return; }
        run.push([x0 + i * step, yOf(v)]);
      });
      if (run.length) runs.push(run);
      ctx.lineWidth = 1.8;
      ctx.strokeStyle = color;
      ctx.shadowColor = color;
      ctx.shadowBlur = 8;
      for (const pts of runs) {
        if (pts.length < 2) continue;
        ctx.beginPath();
        pts.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
        ctx.stroke();
        ctx.lineTo(pts[pts.length - 1][0], h);
        ctx.lineTo(pts[0][0], h);
        ctx.closePath();
        ctx.shadowBlur = 0;
        ctx.fillStyle = fill(color);
        ctx.fill();
        ctx.shadowBlur = 8;
      }
      ctx.shadowBlur = 0;
    }
  }

  /** CSS colour from the host: only #hex / rgb() / hsl() of digits, else a neutral default. */
  const safeColor = (c) => {
    const s = String(c ?? "").trim();
    return /^#[0-9a-f]{3,8}$/i.test(s) || /^(rgb|hsl)a?\(\s*[\d.]+%?(\s*[, ]\s*[\d.]+%?){2}(\s*[,/]\s*[\d.]+%?)?\s*\)$/i.test(s) ? s : "#8a8f98";
  };

  const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  /** KPI tiles: items = [{ id, label, i18n, color }] → creates once, then update by id. */
  function kpiTiles(container, items) {
    container.innerHTML = items
      .map((k) => {
        const label = k.i18n ? t(k.i18n) : k.label;
        const attr = k.i18n ? ` data-i18n="${esc(k.i18n)}"` : "";
        return `<div class="cx-kpi" style="--c:${esc(safeColor(k.color))}"><span${attr}>${esc(label)}</span><b data-k="${esc(k.id)}">—</b></div>`;
      })
      .join("");
    return (id, text) => {
      const el = container.querySelector(`[data-k="${id}"]`);
      if (el && el.textContent !== text) el.textContent = text;
    };
  }

  function specList(container, rows) {
    container.innerHTML = rows
      .filter(([, v]) => v !== "" && v != null)
      .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`)
      .join("");
  }

  const PREF_PRIVACY = "dashboard.privacy";
  const MASK = "•••••••";

  const isPrivate = () => document.documentElement.classList.contains("privacy-on");
  /** Plain-text contexts (tooltips, toasts) where CSS masking cannot apply. */
  const priv = (value) => (isPrivate() ? MASK : value);

  function setPrivacy(on) {
    document.documentElement.classList.toggle("privacy-on", on);
    localStorage.setItem(PREF_PRIVACY, on ? "1" : "0");
    const btn = $("privacyToggle");
    if (btn) {
      btn.setAttribute("aria-pressed", String(on));
      btn.classList.toggle("is-active", on);
    }
    document.dispatchEvent(new CustomEvent("dash:privacy", { detail: on }));
  }

  function bootPrivacy() {
    setPrivacy(localStorage.getItem(PREF_PRIVACY) === "1");
    $("privacyToggle")?.addEventListener("click", () => setPrivacy(!isPrivate()));
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "h") {
        e.preventDefault();
        setPrivacy(!isPrivate());
      }
    });
  }

  window.Dash = {
    $, api, esc, t, engineText, numFixed, fmtBytes, fmtBits, fmtNum, fmtPct, fmtMHz, fmtDuration, fmtTemp, fmtVolt, colorAt, heatAt, cssVar, safeColor,
    gaugeMarkup, setSegments, setReadout, drawChart, kpiTiles, specList, toast, isPrivate, priv, bootPrivacy,
  };
})();

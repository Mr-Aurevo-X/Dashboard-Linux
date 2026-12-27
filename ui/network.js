/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* Network tab: per-adapter download / upload gauges, 60 s history, addresses. */
(function () {
  "use strict";

  const { $, api, fmtBytes, fmtBits, gaugeMarkup, setSegments, setReadout, toast, t, engineText, numFixed } = window.Dash;

  const POLL_MS = 1000;
  const HISTORY = 60;
  const FLOOR_BPS = 1024;
  const DEFAULT_LINK_BYTES = 125e6;
  const ACTIVE_BPS = 16 * 1024;
  const PREF_UNIT = "dashboard.netUnit";
  const PREF_VIRTUAL = "dashboard.netVirtual";
  const TYPE_KEY = { ethernet: "netEthernet", wifi: "netWifi", mobile: "netMobile", other: "netVirtualType" };
  const typeLabel = (kind) => t(TYPE_KEY[kind] || "kindNetwork");
  const ICONS = {
    ethernet:
      '<svg viewBox="0 0 24 24"><path d="M5 9h14v8h-3v2H8v-2H5z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M9 12v2M12 12v2M15 12v2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    wifi:
      '<svg viewBox="0 0 24 24"><path d="M3 9.5a13 13 0 0 1 18 0M6 13a8.5 8.5 0 0 1 12 0M9 16.4a4 4 0 0 1 6 0" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><circle cx="12" cy="19.2" r="1.3" fill="currentColor"/></svg>',
    other:
      '<svg viewBox="0 0 24 24"><rect x="4" y="5" width="16" height="11" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M9 20h6M12 16v4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
  };

  const grid = $("netGrid");
  const cards = new Map();
  const session = { start: new Map() };
  let inFlight = false;
  let firstLoad = true;
  let visible = false;

  const unit = () => $("netUnit").value;

  function fmtRate(bps) {
    const text = unit() === "bits" ? fmtBits(bps * 8) : fmtBytes(bps);
    const [num, u] = text.split(" ");
    return { num, unit: `${u}/s`, text: `${text}/s` };
  }

  function fraction(bps, linkBps) {
    const max = linkBps ? linkBps / 8 : DEFAULT_LINK_BYTES;
    if (bps <= FLOOR_BPS) return 0;
    return Math.log(bps / FLOOR_BPS) / Math.log(max / FLOOR_BPS);
  }

  function fmtLink(bps) {
    if (!bps) return "";
    return bps >= 1e9 ? `${numFixed(bps / 1e9, 1)} Gb/s` : `${Math.round(bps / 1e6)} Mb/s`;
  }

  function createCard(a) {
    const el = document.createElement("article");
    el.className = "net-card";
    el.dataset.id = a.id;
    el.innerHTML =
      '<div class="drive-head">' +
      '<span class="net-icon"></span>' +
      '<div class="drive-name"><strong></strong><span></span></div>' +
      '<span class="chip net-state"></span>' +
      "</div>" +
      '<div class="net-gauges">' +
      `<figure class="net-gauge rx"><div class="gauge">${gaugeMarkup()}</div><figcaption><i></i><span data-i18n="rx">${t("rx")}</span></figcaption></figure>` +
      `<figure class="net-gauge tx"><div class="gauge">${gaugeMarkup()}</div><figcaption><i></i><span data-i18n="tx">${t("tx")}</span></figcaption></figure>` +
      "</div>" +
      `<canvas class="spark" height="64" aria-label="${t("hist60")}"></canvas>` +
      '<dl class="stats net-stats">' +
      `<div><dt data-i18n="received">${t("received")}</dt><dd data-k="rx"></dd></div>` +
      `<div><dt data-i18n="sent">${t("sent")}</dt><dd data-k="tx"></dd></div>` +
      `<div><dt data-i18n="link">${t("link")}</dt><dd data-k="link"></dd></div>` +
      '<div class="wide"><dt>IPv4</dt><dd><span class="sensitive" data-k="ipv4"></span></dd></div>' +
      '<div class="wide"><dt>MAC</dt><dd><span class="sensitive" data-k="mac"></span></dd></div>' +
      '<div class="full"><dt>IPv6</dt><dd><span class="sensitive" data-k="ipv6"></span></dd></div>' +
      "</dl>";
    return { el, rx: [], tx: [], peakRx: 0, peakTx: 0, connected: a.connected };
  }

  function setNetGauge(gauge, bps, linkBps, peak) {
    const r = fmtRate(bps);
    setSegments(gauge, fraction(bps, linkBps));
    setReadout(gauge, r.num, r.unit, t("peak", { n: fmtRate(peak).text }));
  }

  function updateCard(card, a) {
    const { el } = card;
    const type = a.type in ICONS ? a.type : "other";
    el.classList.toggle("is-down", !a.connected);
    el.classList.toggle("is-rx", a.rx_bps >= ACTIVE_BPS);
    el.classList.toggle("is-tx", a.tx_bps >= ACTIVE_BPS);
    el.querySelector(".net-icon").innerHTML = ICONS[type];
    el.querySelector(".net-icon").dataset.type = type;
    el.querySelector(".drive-name strong").textContent = a.name;
    const sub = el.querySelector(".drive-name span");
    const description = engineText(a.description);
    sub.textContent = `${typeLabel(a.type)} · ${description}`;
    sub.title = description;
    const state = el.querySelector(".net-state");
    state.textContent = a.connected ? t("netUp") : t("netDown");
    state.classList.toggle("on", a.connected);

    card.rx.push(a.rx_bps);
    card.tx.push(a.tx_bps);
    if (card.rx.length > HISTORY) card.rx.shift();
    if (card.tx.length > HISTORY) card.tx.shift();
    card.peakRx = Math.max(card.peakRx, a.rx_bps);
    card.peakTx = Math.max(card.peakTx, a.tx_bps);

    setNetGauge(el.querySelector(".net-gauge.rx .gauge"), a.rx_bps, a.link_bps, card.peakRx);
    setNetGauge(el.querySelector(".net-gauge.tx .gauge"), a.tx_bps, a.link_bps, card.peakTx);
    el.querySelector('[data-k="rx"]').textContent = fmtBytes(a.rx_total);
    el.querySelector('[data-k="tx"]').textContent = fmtBytes(a.tx_total);
    el.querySelector('[data-k="link"]').textContent = fmtLink(a.link_bps) || "—";
    el.querySelector('[data-k="ipv4"]').textContent = a.ipv4.join(", ") || "—";
    el.querySelector('[data-k="mac"]').textContent = a.mac || "—";
    const v6 = el.querySelector('[data-k="ipv6"]');
    v6.textContent = a.ipv6[0] || "—";
    v6.title = window.Dash.isPrivate() ? "" : a.ipv6.join("\n");
    if (visible) drawSpark(card);
  }

  function drawSpark(card) {
    const canvas = card.el.querySelector(".spark");
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(w * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const max = Math.max(64 * 1024, ...card.rx, ...card.tx) * 1.15;
    const step = w / (HISTORY - 1);
    const css = getComputedStyle(card.el);

    ctx.strokeStyle = "rgba(255,255,255,0.05)";
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      const y = Math.round((h * i) / 4) + 0.5;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    for (const [series, color] of [
      [card.rx, css.getPropertyValue("--net-rx").trim()],
      [card.tx, css.getPropertyValue("--net-tx").trim()],
    ]) {
      if (series.length < 2) continue;
      const x0 = w - (series.length - 1) * step;
      ctx.beginPath();
      series.forEach((v, i) => {
        const x = x0 + i * step;
        const y = h - (v / max) * (h - 4) - 2;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.lineWidth = 1.8;
      ctx.strokeStyle = color;
      ctx.shadowColor = color;
      ctx.shadowBlur = 8;
      ctx.stroke();
      ctx.shadowBlur = 0;
      ctx.lineTo(w, h);
      ctx.lineTo(x0, h);
      ctx.closePath();
      const fill = ctx.createLinearGradient(0, 0, 0, h);
      fill.addColorStop(0, `${color}4d`);
      fill.addColorStop(1, `${color}00`);
      ctx.fillStyle = fill;
      ctx.fill();
    }
  }

  function renderSummary(list) {
    const rx = list.reduce((s, a) => s + a.rx_bps, 0);
    const tx = list.reduce((s, a) => s + a.tx_bps, 0);
    let sessRx = 0;
    let sessTx = 0;
    for (const a of list) {
      if (!session.start.has(a.id)) session.start.set(a.id, [a.rx_total, a.tx_total]);
      const [r0, t0] = session.start.get(a.id);
      sessRx += Math.max(0, a.rx_total - r0);
      sessTx += Math.max(0, a.tx_total - t0);
    }
    $("netRx").textContent = fmtRate(rx).text;
    $("netTx").textContent = fmtRate(tx).text;
    $("netSessRx").textContent = fmtBytes(sessRx);
    $("netSessTx").textContent = fmtBytes(sessTx);
    $("netCount").textContent = String(list.filter((a) => a.connected).length);
    $("netSummary").classList.toggle("is-rx", rx >= ACTIVE_BPS);
    $("netSummary").classList.toggle("is-tx", tx >= ACTIVE_BPS);
    $("netMeta").textContent =
      t("netMeta", { n: list.length, c: list.filter((a) => a.connected).length });
  }

  let lastList = null;

  function render(list) {
    lastList = list;
    const seen = new Set();
    list.forEach((a, idx) => {
      seen.add(a.id);
      let card = cards.get(a.id);
      if (!card) {
        card = createCard(a);
        cards.set(a.id, card);
        if (!firstLoad) {
          card.el.classList.add("is-new");
          setTimeout(() => card.el.classList.remove("is-new"), 2500);
          toast(t("netFound", { name: a.name }), "add");
        }
      } else if (card.connected !== a.connected) {
        toast(t("netState", { name: a.name, state: a.connected ? t("netUp") : t("netDown") }), a.connected ? "add" : "remove");
      }
      card.connected = a.connected;
      if (grid.children[idx] !== card.el) grid.insertBefore(card.el, grid.children[idx] || null);
      updateCard(card, a);
    });
    for (const [id, card] of cards) {
      if (seen.has(id)) continue;
      cards.delete(id);
      card.el.classList.add("is-leaving");
      setTimeout(() => card.el.remove(), 380);
    }
    $("netEmpty").hidden = list.length > 0;
    renderSummary(list);
    firstLoad = false;
  }

  async function refresh() {
    const a = api();
    if (inFlight || document.hidden || !a || !a.net_stats) return;
    inFlight = true;
    try {
      const res = await a.net_stats($("netVirtual").checked);
      if (res && res.ok) render(res.adapters || []);
    } catch (_) {
      /* bridge busy — next tick */
    } finally {
      inFlight = false;
    }
  }

  function setVisible(on) {
    visible = on;
    if (on) for (const card of cards.values()) drawSpark(card);
  }

  function boot() {
    const savedUnit = localStorage.getItem(PREF_UNIT);
    if (savedUnit) $("netUnit").value = savedUnit;
    $("netVirtual").checked = localStorage.getItem(PREF_VIRTUAL) === "1";
    $("netUnit").addEventListener("change", () => localStorage.setItem(PREF_UNIT, unit()));
    $("netVirtual").addEventListener("change", () => {
      localStorage.setItem(PREF_VIRTUAL, $("netVirtual").checked ? "1" : "0");
      refresh();
    });
    window.addEventListener("resize", () => setVisible(visible));
    refresh();
    setInterval(refresh, POLL_MS);
  }

  document.addEventListener("dash:lang", () => {
    if (lastList) render(lastList);
  });
  window.Dash.network = { boot, setVisible };
})();

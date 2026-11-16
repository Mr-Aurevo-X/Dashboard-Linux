/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Connections tab (K-9 mechanics): programs, countries, services, live connection table, alerts. */
(function () {
  "use strict";

  const { $, api, fmtBytes, colorAt, toast, isPrivate, priv } = window.Dash;

  const POLL_MS = 2000;
  const TOP_N = 6;
  const MAX_ROWS = 200;
  const MAX_ALERTS = 30;
  const WARMUP_POLLS = 3;
  const RATE_COOLDOWN_MS = 60000;
  const PREF_THRESHOLD = "dashboard.cxThreshold";
  const PREF_RDNS = "dashboard.cxRdns";
  const CLOSED_PROGRAM = "(fermée)";

  let inFlight = false;
  let visible = false;
  let proto = "all";
  let last = null;
  let polls = 0;
  const knownPrograms = new Set();
  const flaggedSeen = new Set();
  const lastRateAlert = new Map();
  const alerts = [];

  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  const rate = (bps) => (bps > 0 ? `${fmtBytes(bps)}/s` : "—");

  function hashColor(name) {
    let h = 0;
    for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
    return colorAt((h % 1000) / 1500);
  }

  /** `{ip}` in text is replaced by the (maskable) IP. */
  function pushAlert(level, text, ip = "") {
    alerts.unshift({ level, text, ip, time: new Date().toLocaleTimeString("fr-BE") });
    if (alerts.length > MAX_ALERTS) alerts.pop();
    if (level === "crit") toast(text.replace("{ip}", priv(ip)), "remove");
  }

  const alertHtml = (a) => esc(a.text).replace("{ip}", `<span class="sensitive">${esc(a.ip)}</span>`);

  function evaluateAlerts(res) {
    polls++;
    const warm = polls <= WARMUP_POLLS;
    const now = Date.now();
    const threshold = Number($("cxThreshold").value) * 1024 * 1024;
    for (const p of res.programs) {
      if (p.name === CLOSED_PROGRAM) continue;
      if (!knownPrograms.has(p.name)) {
        knownPrograms.add(p.name);
        if (!warm) pushAlert("info", `Nouveau programme réseau : ${p.name}`);
      }
      const total = p.rx_bps + p.tx_bps;
      if (threshold > 0 && total >= threshold && now - (lastRateAlert.get(p.name) || 0) > RATE_COOLDOWN_MS) {
        lastRateAlert.set(p.name, now);
        pushAlert("warn", `${p.name} dépasse ${$("cxThreshold").value} Mo/s (↓ ${rate(p.rx_bps)} · ↑ ${rate(p.tx_bps)})`);
      }
    }
    for (const c of res.connections) {
      if (!c.flagged) continue;
      const key = `${c.program}|${c.remote}`;
      if (flaggedSeen.has(key)) continue;
      flaggedSeen.add(key);
      pushAlert("crit", `${c.program} → {ip} (liste noire${c.asn ? ` · ${c.asn}` : ""})`, c.remote);
    }
  }

  function topList(el, items, valueOf, labelOf, metaOf) {
    const max = Math.max(1, ...items.map(valueOf));
    el.innerHTML = items
      .slice(0, TOP_N)
      .map((it, i) => {
        const f = valueOf(it) / max;
        return (
          `<li style="--c:${colorAt(0.05 + (i / TOP_N) * 0.6)}">` +
          `<div class="top-row"><span class="top-label">${labelOf(it)}</span><span class="top-meta">${esc(metaOf(it))}</span></div>` +
          `<div class="top-bar"><i style="width:${(f * 100).toFixed(1)}%"></i></div>` +
          "</li>"
        );
      })
      .join("") || '<li class="muted">—</li>';
  }

  function rowMatches(c, q) {
    if (proto !== "all" && c.proto !== proto) return false;
    if (!q) return true;
    return [c.program, c.remote, c.host, c.asn, c.service, c.country, c.country_name, String(c.rport)]
      .some((v) => String(v || "").toLowerCase().includes(q));
  }

  function closeButton(c) {
    if (!c.closable) {
      const why = c.proto === "udp" ? "UDP : pas de connexion à couper" : "Couper une connexion demande les droits root sous Linux";
      return `<button type="button" class="cx-kill" disabled title="${esc(why)}">Couper</button>`;
    }
    const armed = armedKey === connKey(c) ? " is-armed" : "";
    return (
      `<button type="button" class="cx-kill${armed}" data-lport="${c.local_port}" data-remote="${esc(c.remote)}" data-rport="${c.rport}"` +
      ` title="Couper ${esc(c.program)} → ${esc(priv(c.remote))}:${c.rport}">${armed ? "Confirmer ?" : "Couper"}</button>`
    );
  }

  const connKey = (c) => `${c.local_port}|${c.remote}|${c.rport}`;
  let armedKey = "";
  let armedTimer = 0;

  async function onKillClick(btn) {
    const key = `${btn.dataset.lport}|${btn.dataset.remote}|${btn.dataset.rport}`;
    if (armedKey !== key) {
      armedKey = key;
      clearTimeout(armedTimer);
      armedTimer = setTimeout(() => { armedKey = ""; if (last) renderTable(last.connections); }, 3000);
      if (last) renderTable(last.connections);
      return;
    }
    armedKey = "";
    clearTimeout(armedTimer);
    btn.disabled = true;
    const res = await api().close_connection(Number(btn.dataset.lport), btn.dataset.remote, Number(btn.dataset.rport));
    if (res && res.ok) {
      toast(`Connexion coupée : ${priv(btn.dataset.remote)}:${btn.dataset.rport}`, "remove");
      pushAlert("info", `Connexion coupée manuellement : {ip}:${btn.dataset.rport}`, btn.dataset.remote);
      renderAlerts();
      refresh();
    } else {
      toast(`Impossible de couper : ${res?.error || "erreur"}`, "remove");
      btn.disabled = false;
    }
  }

  function renderTable(list) {
    const q = $("cxSearch").value.trim().toLowerCase();
    const rows = list.filter((c) => rowMatches(c, q));
    $("cxCount").textContent = `${rows.length} / ${list.length}`;
    $("cxRows").innerHTML = rows
      .slice(0, MAX_ROWS)
      .map(
        (c) =>
          `<tr class="${c.flagged ? "is-flagged" : ""}${c.rx_bps + c.tx_bps > 16384 ? " is-active" : ""}">` +
          `<td><span class="prog-dot" style="--c:${hashColor(c.program)}"></span>${esc(c.program)}<small>${esc(c.pid)}</small></td>` +
          `<td><span class="proto ${c.proto}">${c.proto.toUpperCase()}</span></td>` +
          `<td class="mono"><span class="sensitive">${esc(c.remote)}</span><small>:${c.rport}</small></td>` +
          `<td class="ellip" title="${esc(isPrivate() ? c.asn : [c.host, c.asn].filter(Boolean).join("\n"))}">` +
          `${c.host && !isPrivate() ? `<span class="sensitive">${esc(c.host)}</span>` : esc(c.asn || "—")}</td>` +
          `<td>${c.country ? `<span class="cc" title="${esc(c.country_name)}">${esc(c.country)}</span>` : "—"}</td>` +
          `<td>${esc(c.service || "—")}</td>` +
          `<td><span class="state s-${(c.state || "").toLowerCase()}">${esc(c.state || "—")}</span></td>` +
          `<td class="mono num rx">${rate(c.rx_bps)}</td>` +
          `<td class="mono num tx">${rate(c.tx_bps)}</td>` +
          `<td>${closeButton(c)}</td>` +
          "</tr>"
      )
      .join("");
  }

  function renderAlerts() {
    $("cxAlerts").innerHTML =
      alerts.map((a) => `<li class="al-${esc(a.level)}"><time>${esc(a.time)}</time><span>${alertHtml(a)}</span></li>`).join("") ||
      '<li class="al-none"><span>Aucune alerte.</span></li>';
  }

  function renderBanner(res) {
    const cap = res.capture || {};
    let text = "";
    if (!cap.available) text = "Compteurs de sockets indisponibles : liste des connexions disponible, mais pas les débits.";
    else if (cap.error) text = `Lecture des sockets en erreur : ${cap.error}`;
    else if (!res.geo) text = "Bases GeoLite2 absentes (data/geo) : pays et ASN indisponibles.";
    $("cxBanner").hidden = !text;
    $("cxBanner").textContent = text;
  }

  function render(res) {
    const s = res.summary;
    $("cxTcp").textContent = s.tcp;
    $("cxUdp").textContent = s.udp;
    $("cxPrograms").textContent = s.programs;
    $("cxHosts").textContent = s.hosts;
    $("cxCountries").textContent = s.countries;
    $("cxFlagged").textContent = s.flagged;
    $("cxFlaggedKpi").classList.toggle("is-alert", s.flagged > 0);
    topList(
      $("cxTopPrograms"),
      res.programs,
      (p) => p.rx_bps + p.tx_bps + p.conns,
      (p) => `<b>${esc(p.name)}</b> <small class="muted">×${p.conns}</small>`,
      (p) => `↓ ${rate(p.rx_bps)} · ↑ ${rate(p.tx_bps)}`
    );
    topList(
      $("cxTopCountries"),
      res.countries,
      (c) => c.conns,
      (c) => `<span class="cc">${esc(c.code)}</span> ${esc(c.name)}`,
      (c) => `${c.conns} conn. · ${fmtBytes(c.bytes)}`
    );
    topList($("cxTopServices"), res.services, (s2) => s2.conns, (s2) => `<b>${esc(s2.name)}</b>`, (s2) => `${s2.conns} conn.`);
    renderTable(res.connections);
    renderBanner(res);
    $("cxMeta").textContent =
      `${res.connections.length} connexions · ${new Date().toLocaleTimeString("fr-BE")}`;
  }

  async function refresh() {
    const a = api();
    if (inFlight || document.hidden || !a || !a.conn_stats) return;
    inFlight = true;
    try {
      const res = await a.conn_stats($("cxRdns").checked);
      if (!res || !res.ok) return;
      last = res;
      evaluateAlerts(res);
      $("cxBlCount").textContent = res.blacklist?.count ?? 0;
      $("cxOpenK9").hidden = !res.k9;
      renderAlerts();
      if (visible) render(res);
    } catch (_) {
      /* bridge busy — next tick */
    } finally {
      inFlight = false;
    }
  }

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  async function blacklistAction(method) {
    const a = api();
    if (!a) return;
    const res = await a[method]();
    if (res && res.ok) {
      $("cxBlCount").textContent = res.count;
      flaggedSeen.clear();
      toast(res.count ? `Liste noire : ${res.count} entrées` : "Liste noire vidée", "add");
      refresh();
    } else if (res && res.error) {
      toast(`Liste noire : ${res.error}`, "remove");
    }
  }

  function boot() {
    const saved = localStorage.getItem(PREF_THRESHOLD);
    if (saved !== null) $("cxThreshold").value = saved;
    $("cxRdns").checked = localStorage.getItem(PREF_RDNS) !== "0";
    $("cxThreshold").addEventListener("change", () => localStorage.setItem(PREF_THRESHOLD, $("cxThreshold").value));
    $("cxRdns").addEventListener("change", () => localStorage.setItem(PREF_RDNS, $("cxRdns").checked ? "1" : "0"));
    $("cxBlImport").addEventListener("click", () => blacklistAction("import_blacklist"));
    $("cxBlClear").addEventListener("click", () => blacklistAction("clear_blacklist"));
    $("cxOpenK9").addEventListener("click", async () => {
      const res = await api().open_k9();
      if (res && !res.ok) toast(`K-9 : ${res.error}`, "remove");
    });
    $("cxSearch").addEventListener("input", () => last && renderTable(last.connections));
    $("cxRows").addEventListener("click", (e) => {
      const btn = e.target.closest(".cx-kill");
      if (btn && !btn.disabled) onKillClick(btn);
    });
    document.querySelectorAll("#cxProto button").forEach((b) =>
      b.addEventListener("click", () => {
        proto = b.dataset.proto;
        document.querySelectorAll("#cxProto button").forEach((x) => x.classList.toggle("active", x === b));
        if (last) renderTable(last.connections);
      })
    );
    document.addEventListener("dash:privacy", () => last && renderTable(last.connections));
    renderAlerts();
    refresh();
    setInterval(refresh, POLL_MS);
  }

  window.Dash.connections = { boot, setVisible };
})();

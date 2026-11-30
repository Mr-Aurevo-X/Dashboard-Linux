/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Connections tab (K-9 mechanics): programs, countries, services, live connection table, alerts. */
(function () {
  "use strict";

  const { $, api, fmtBytes, colorAt, toast, isPrivate, priv, t } = window.Dash;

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

  /** GeoLite stores a French name. The visible label follows the sidebar language. */
  function countryName(code, fallback) {
    const iso = String(code || "").toUpperCase();
    if (!/^[A-Z]{2}$/.test(iso)) return fallback || "";
    try {
      const loc = window.DashI18n ? window.DashI18n.locale() : "fr-FR";
      const label = new Intl.DisplayNames([loc], { type: "region" }).of(iso);
      if (label && label.toUpperCase() !== iso) return label;
    } catch (_) {}
    return fallback || iso;
  }

  function hashColor(name) {
    let h = 0;
    for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
    return colorAt((h % 1000) / 1500);
  }

  /** `{ip}` in text is replaced by the (maskable) IP. */
  function pushAlert(level, text, ip = "") {
    alerts.unshift({ level, text, ip, time: new Date().toLocaleTimeString(window.DashI18n ? window.DashI18n.locale() : "fr-FR") });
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
        if (!warm) pushAlert("info", t("newProg", { name: p.name }));
      }
      const total = p.rx_bps + p.tx_bps;
      if (threshold > 0 && total >= threshold && now - (lastRateAlert.get(p.name) || 0) > RATE_COOLDOWN_MS) {
        lastRateAlert.set(p.name, now);
        pushAlert("warn", t("overRate", { name: p.name, n: $("cxThreshold").value, rx: rate(p.rx_bps), tx: rate(p.tx_bps) }));
      }
    }
    for (const c of res.connections) {
      if (!c.flagged) continue;
      const key = `${c.program}|${c.remote}`;
      if (flaggedSeen.has(key)) continue;
      flaggedSeen.add(key);
      pushAlert("crit", t("blackHit", { name: c.program, ip: "{ip}", asn: c.asn ? ` · ${c.asn}` : "" }), c.remote);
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
    return [c.program, c.remote, c.host, c.asn, c.service, c.country, countryName(c.country, c.country_name), String(c.rport)]
      .some((v) => String(v || "").toLowerCase().includes(q));
  }

  function closeButton(c) {
    if (!c.closable) {
      const why = c.proto === "udp" ? t("udpWhy") : c.remote.includes(":") ? t("ipv6Why") : t("cutRoot");
      return `<button type="button" class="cx-kill" disabled title="${esc(why)}">${esc(t("cut"))}</button>`;
    }
    const armed = armedKey === connKey(c) ? " is-armed" : "";
    return (
      `<button type="button" class="cx-kill${armed}" data-lport="${c.local_port}" data-remote="${esc(c.remote)}" data-rport="${c.rport}"` +
      ` title="${esc(t("cutTitle", { prog: c.program, remote: priv(c.remote), port: c.rport }))}">${esc(armed ? t("confirm") : t("cut"))}</button>`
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
      toast(t("cutDone", { remote: priv(btn.dataset.remote), port: btn.dataset.rport }), "remove");
      pushAlert("info", t("cutManual", { ip: "{ip}", port: btn.dataset.rport }), btn.dataset.remote);
      renderAlerts();
      refresh();
    } else {
      toast(t("cutFail", { err: res?.error || t("err") }), "remove");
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
          `<td><span class="prog-dot" style="--c:${hashColor(c.program)}"></span>${esc(c.program === CLOSED_PROGRAM ? t("closedProg") : c.program)}<small>${esc(c.pid)}</small></td>` +
          `<td><span class="proto ${c.proto}">${c.proto.toUpperCase()}</span></td>` +
          `<td class="mono"><span class="sensitive">${esc(c.remote)}</span><small>:${c.rport}</small></td>` +
          `<td class="ellip" title="${esc(isPrivate() ? c.asn : [c.host, c.asn].filter(Boolean).join("\n"))}">` +
          `${c.host && !isPrivate() ? `<span class="sensitive">${esc(c.host)}</span>` : esc(c.asn || "—")}</td>` +
          `<td>${c.country ? `<span class="cc" title="${esc(countryName(c.country, c.country_name))}">${esc(c.country)}</span>` : "—"}</td>` +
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
      `<li class="al-none"><span>${esc(t("noAlerts"))}</span></li>`;
  }

  function renderBanner(res) {
    const cap = res.capture || {};
    let text = "";
    if (!cap.available) text = t("noNpcap");
    else if (cap.error) text = t("npcapErr", { err: cap.error });
    else if (!res.geo) text = t("noGeo");
    if (res.admin === false) {
      const note = t("cxStandard");
      text = text ? `${text} ${note}` : note;
    }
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
      (p) => `<b>${esc(p.name === CLOSED_PROGRAM ? t("closedProg") : p.name)}</b> <small class="muted">×${p.conns}</small>`,
      (p) => `↓ ${rate(p.rx_bps)} · ↑ ${rate(p.tx_bps)}`
    );
    topList(
      $("cxTopCountries"),
      res.countries,
      (c) => c.conns,
      (c) => `<span class="cc">${esc(c.code)}</span> ${esc(countryName(c.code, c.name))}`,
      (c) => t("connBytes", { n: c.conns, b: fmtBytes(c.bytes) })
    );
    topList($("cxTopServices"), res.services, (s2) => s2.conns, (s2) => `<b>${esc(s2.name)}</b>`, (s2) => t("connCount", { n: s2.conns }));
    renderTable(res.connections);
    renderBanner(res);
    $("cxMeta").textContent =
      t("connsMeta", {
        n: res.connections.length,
        p: res.capture?.packets ?? 0,
        time: new Date().toLocaleTimeString(window.DashI18n ? window.DashI18n.locale() : "fr-FR"),
      });
  }

  let refreshQueued = false;

  async function refresh(followUp) {
    const a = api();
    if (document.hidden || !a || !a.conn_stats) return;
    if (inFlight) {
      if (followUp) refreshQueued = true;
      return;
    }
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
      if (refreshQueued) {
        refreshQueued = false;
        refresh(true);
      }
    }
  }

  let captureChain = Promise.resolve();

  function captureWanted() {
    return visible && !document.hidden;
  }

  function syncCapture() {
    const want = captureWanted();
    captureChain = captureChain.then(async () => {
      const a = api();
      if (!a || typeof a.conn_watch !== "function") return;
      try {
        await a.conn_watch(want);
      } catch (_) {
        /* bridge busy — the next tab change retries */
      }
    });
    return captureChain;
  }

  async function setVisible(on) {
    visible = on;
    await syncCapture();
    if (!captureWanted()) return;
    if (last) render(last);
    refresh(true);
  }

  async function blacklistAction(method) {
    const a = api();
    if (!a) return;
    let res = null;
    if (method === "import_blacklist") res = await a.import_blacklist();
    else if (method === "clear_blacklist") res = await a.clear_blacklist(true);
    else return;
    if (res && res.ok) {
      $("cxBlCount").textContent = res.count;
      flaggedSeen.clear();
      toast(res.count ? t("blCount", { n: res.count }) : t("blEmpty"), "add");
      refresh();
    } else if (res && res.error) {
      toast(t("blErr", { err: res.error }), "remove");
    }
  }

  function boot() {
    const saved = localStorage.getItem(PREF_THRESHOLD);
    if (saved !== null) $("cxThreshold").value = saved;
    $("cxRdns").checked = localStorage.getItem(PREF_RDNS) !== "0";
    $("cxThreshold").addEventListener("change", () => localStorage.setItem(PREF_THRESHOLD, $("cxThreshold").value));
    $("cxRdns").addEventListener("change", () => localStorage.setItem(PREF_RDNS, $("cxRdns").checked ? "1" : "0"));
    $("cxBlImport").addEventListener("click", () => blacklistAction("import_blacklist"));
    let blArmed = false;
    let blTimer = 0;
    const clearBtn = $("cxBlClear");
    const disarmClear = () => {
      blArmed = false;
      clearTimeout(blTimer);
      clearBtn.classList.remove("is-armed");
      clearBtn.textContent = t("cxClear");
      clearBtn.title = t("cxClearTitle");
    };
    clearBtn.addEventListener("click", () => {
      if (!blArmed) {
        blArmed = true;
        clearBtn.classList.add("is-armed");
        clearBtn.textContent = t("confirmClear");
        clearBtn.title = t("cxClearAgain");
        clearTimeout(blTimer);
        blTimer = setTimeout(disarmClear, 3000);
        return;
      }
      disarmClear();
      blacklistAction("clear_blacklist");
    });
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
    document.addEventListener("dash:lang", () => {
      if (blArmed) {
        clearBtn.textContent = t("confirmClear");
        clearBtn.title = t("cxClearAgain");
      } else {
        disarmClear();
      }
      renderAlerts();
      if (last && visible) render(last);
    });
    document.addEventListener("visibilitychange", () => {
      if (!visible) return;
      syncCapture().then(() => {
        if (!document.hidden) refresh(true);
      });
    });
    window.addEventListener("pagehide", () => {
      visible = false;
      syncCapture();
    });
    renderAlerts();
    refresh();
    setInterval(refresh, POLL_MS);
  }

  window.Dash.connections = { boot, setVisible };
})();

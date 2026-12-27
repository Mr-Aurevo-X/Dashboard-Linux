/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* Connections tab: programs, countries, services, live connection table, alerts. */
(function () {
  "use strict";

  const { $, api, fmtBytes, colorAt, toast, isPrivate, priv, t, engineText } = window.Dash;

  const POLL_MS = 2000;
  const TOP_N = 6;
  const MAX_ROWS = 200;
  const MAX_ALERTS = 30;
  const WARMUP_POLLS = 3;
  const RATE_COOLDOWN_MS = 60000;
  const PREF_THRESHOLD = "dashboard.cxThreshold";
  /** Before 0.8.2 the host-name option lived here (key absent = on). "1" means the user ticked it again. */
  const LEGACY_PREF_RDNS = "dashboard.cxRdns";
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

  /** The DB-IP data gives a French name. The visible label follows the sidebar language. */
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

  const programName = (name) => (name === CLOSED_PROGRAM ? t("closedProg") : name);

  function hashColor(name) {
    let h = 0;
    for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
    return colorAt((h % 1000) / 1500);
  }

  /** `text` is a function, so an alert follows the language. `{ip}` in it is replaced by the (maskable) IP. */
  function pushAlert(level, text, ip = "") {
    alerts.unshift({ level, text, ip, time: new Date().toLocaleTimeString(window.DashI18n ? window.DashI18n.locale() : "fr-FR") });
    if (alerts.length > MAX_ALERTS) alerts.pop();
    if (level === "crit") toast(text().replace("{ip}", priv(ip)), "remove");
  }

  const alertHtml = ({ text, ip }) => esc(text()).replace("{ip}", `<span class="sensitive">${esc(ip)}</span>`);

  function evaluateAlerts(res) {
    polls++;
    const warm = polls <= WARMUP_POLLS;
    const now = Date.now();
    const threshold = Number($("cxThreshold").value) * 1024 * 1024;
    for (const p of res.programs) {
      if (p.name === CLOSED_PROGRAM) continue;
      if (!knownPrograms.has(p.name)) {
        knownPrograms.add(p.name);
        if (!warm) pushAlert("info", () => t("newProg", { name: p.name }));
      }
      const total = p.rx_bps + p.tx_bps;
      if (threshold > 0 && total >= threshold && now - (lastRateAlert.get(p.name) || 0) > RATE_COOLDOWN_MS) {
        lastRateAlert.set(p.name, now);
        const n = $("cxThreshold").value;
        pushAlert("warn", () => t("overRate", { name: p.name, n, rx: rate(p.rx_bps), tx: rate(p.tx_bps) }));
      }
    }
    for (const c of res.connections) {
      if (!c.flagged) continue;
      const key = `${c.program}|${c.remote}`;
      if (flaggedSeen.has(key)) continue;
      flaggedSeen.add(key);
      pushAlert("crit", () => t("blackHit", { name: programName(c.program), ip: "{ip}", asn: c.asn ? ` · ${engineText(c.asn)}` : "" }), c.remote);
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
    return [programName(c.program), c.remote, c.host, engineText(c.asn), c.service, c.country, countryName(c.country, c.country_name), String(c.rport)]
      .some((v) => String(v || "").toLowerCase().includes(q));
  }

  function closeButton(c) {
    if (!c.closable) {
      const why = c.proto === "udp" ? t("udpWhy") : c.remote.includes(":") ? t("ipv6Why") : t("cutRoot");
      return `<button type="button" class="cx-kill" disabled title="${esc(why)}">${esc(t("cut"))}</button>`;
    }
    const armed = armedKey === connKey(c) ? " is-armed" : "";
    return (
      `<button type="button" class="cx-kill${armed}" data-lport="${esc(c.local_port)}" data-remote="${esc(c.remote)}" data-rport="${esc(c.rport)}"` +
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
      pushAlert("info", () => t("cutManual", { ip: "{ip}", port: btn.dataset.rport }), btn.dataset.remote);
      renderAlerts();
      refresh();
    } else {
      toast(t("cutFail", { err: engineText(res?.error) || t("err") }), "remove");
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
          `<td><span class="prog-dot" style="--c:${hashColor(c.program)}"></span>${esc(programName(c.program))}<small>${esc(c.pid)}</small></td>` +
          `<td><span class="proto ${esc(c.proto)}">${esc(String(c.proto).toUpperCase())}</span></td>` +
          `<td class="mono"><span class="sensitive">${esc(c.remote)}</span><small>:${esc(c.rport)}</small></td>` +
          `<td class="ellip" title="${esc(isPrivate() ? engineText(c.asn) : [c.host, engineText(c.asn)].filter(Boolean).join("\n"))}">` +
          `${c.host && !isPrivate() ? `<span class="sensitive">${esc(c.host)}</span>` : esc(engineText(c.asn) || "—")}</td>` +
          `<td>${c.country ? `<span class="cc" title="${esc(countryName(c.country, c.country_name))}">${esc(c.country)}</span>` : "—"}</td>` +
          `<td>${esc(c.service || "—")}</td>` +
          `<td><span class="state s-${esc((c.state || "").toLowerCase())}">${esc(c.state || "—")}</span></td>` +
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
      (p) => `<b>${esc(programName(p.name))}</b> <small class="muted">×${esc(p.conns)}</small>`,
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
      // The shell decides reverse DNS from the saved setting (off by default); the argument is ignored.
      const res = await a.conn_stats(false);
      if (!res || !res.ok) return;
      last = res;
      evaluateAlerts(res);
      $("cxBlCount").textContent = res.blacklist?.count ?? 0;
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
      toast(t("blErr", { err: engineText(res.error) }), "remove");
    }
  }

  /** Host names (reverse DNS): off by default, saved by the shell in settings.json. */
  async function wireReverseDns() {
    const box = $("cxRdns");
    box.checked = false;
    const a = api();
    if (!a || !a.get_reverse_dns_pref) {
      box.disabled = true;
      return;
    }
    box.addEventListener("change", async () => {
      const want = box.checked;
      try {
        const res = await a.set_reverse_dns_pref(want);
        if (!res || !res.ok) box.checked = !want;
      } catch (_) {
        box.checked = !want;
      }
      refresh();
    });
    try {
      let pref = await a.get_reverse_dns_pref();
      const legacy = localStorage.getItem(LEGACY_PREF_RDNS);
      if (pref && pref.ok && !pref.set && legacy === "1") pref = await a.set_reverse_dns_pref(true);
      if (legacy !== null) localStorage.removeItem(LEGACY_PREF_RDNS);
      box.checked = !!(pref && pref.ok && pref.reverseDns === true);
    } catch (_) {
      box.checked = false;
    }
  }

  function boot() {
    const saved = localStorage.getItem(PREF_THRESHOLD);
    if (saved !== null) $("cxThreshold").value = saved;
    $("cxThreshold").addEventListener("change", () => localStorage.setItem(PREF_THRESHOLD, $("cxThreshold").value));
    wireReverseDns();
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

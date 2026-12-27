/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
/* Fans tab: per-fan RPM gauges + duty cycle, renamable labels, 60 s history, temperatures and rail voltages. Read-only. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, esc, fmtNum, fmtPct, fmtTemp, fmtVolt, heatAt } = D;

  const HISTORY = 60;
  const PREF_NAMES = "dashboard.fanNames";
  const PREF_EMPTY = "dashboard.fanShowEmpty";
  const PALETTE = ["#4fd1ff", "#2fd6b5", "#b06bff", "#f0b446", "#ff6e3c", "#7c6cff", "#ff2d55", "#8be04e", "#3fb8ff"];
  const GROUP_KEY = { cpu: "grpCpu", gpu: "grpGpu", board: "grpBoard", memory: "grpMemory", other: "grpOther" };
  const groupName = (g) => (GROUP_KEY[g] ? D.t(GROUP_KEY[g]) : g);
  const RAIL_TOLERANCE = 0.05;
  const CMOS_LOW_V = 2.8;
  const unreliableHint = () => D.t("unreliableHint");

  const meta = new Map();
  const hist = new Map();
  const tempHist = new Map();
  const names = loadNames();
  let visible = false;
  let last = null;
  let cardsKey = "";
  let editing = false;

  function loadNames() {
    try {
      return JSON.parse(localStorage.getItem(PREF_NAMES) || "{}") || {};
    } catch (_) {
      return {};
    }
  }

  /** The engine names network cards in French only. */
  const local = (name) => String(name ?? "").replace("Carte réseau", D.t("netCard"));
  const label = (f) => names[f.id] || local(f.name);

  /** Gauge scale: highest of session peak, LHM max and the duty-cycle extrapolation, rounded up to 500 rpm. */
  function track(f) {
    const m = meta.get(f.id) || { peak: 0, scale: 1000, seen: false };
    const rpm = f.rpm || 0;
    m.peak = Math.max(m.peak, rpm, f.max_rpm || 0);
    m.seen = m.seen || rpm > 0;
    const est = f.pct >= 30 && rpm > 0 ? (rpm * 100) / f.pct : 0;
    m.scale = Math.max(m.scale, Math.ceil(Math.max(m.peak, est) / 500) * 500);
    meta.set(f.id, m);
    const h = hist.get(f.id) || [];
    h.push(rpm);
    if (h.length > HISTORY) h.shift();
    hist.set(f.id, h);
    return m;
  }

  function shown(fans) {
    const all = $("fanShowEmpty").checked;
    return fans.filter((f) => f.group === "gpu" || all || meta.get(f.id)?.seen);
  }

  function stateText(f) {
    if (f.rpm > 0) return f.pct != null ? D.t("fanCmd", { n: fmtPct(f.pct) }) : D.t("fanRunning");
    if (f.group === "gpu") return D.t("fanZero");
    return meta.get(f.id)?.seen ? D.t("fanStopped") : D.t("fanEmpty");
  }

  function buildCards(list) {
    $("fanGrid").innerHTML = list
      .map((f, i) =>
        `<article class="fan-card" data-id="${esc(f.id)}" style="--c:${PALETTE[i % PALETTE.length]}">` +
        '<header class="fan-head">' +
        `<span class="fan-name" title="${esc(D.t("fanRenameTitle"))}">${esc(label(f))}</span>` +
        `<button type="button" class="fan-rename" title="${esc(D.t("fanRename"))}" aria-label="${esc(D.t("fanRename"))} ${esc(label(f))}">✎</button>` +
        `<em class="fan-src">${esc(groupName(f.group) || local(f.hw))}</em></header>` +
        `<div class="gauge gauge-lg">${D.gaugeMarkup()}</div>` +
        `<div class="fan-pwm"><span data-i18n="fanDuty">${esc(D.t("fanDuty"))}</span><div class="top-bar"><i></i></div><b>—</b></div>` +
        `<dl class="fan-stats"><div><dt data-i18n="fanPeak">${esc(D.t("fanPeak"))}</dt><dd data-k="peak">—</dd></div><div><dt data-i18n="fanScale">${esc(D.t("fanScale"))}</dt><dd data-k="scale">—</dd></div></dl>` +
        "</article>"
      )
      .join("") || `<p class="muted">${esc(D.t("fanNone"))}</p>`;
    $("fanLegend").innerHTML = list
      .map((f, i) => `<i style="--c:${PALETTE[i % PALETTE.length]}"></i>${esc(label(f))}`)
      .join(" ");
  }

  function renderCards(list) {
    const lang = window.DashI18n ? window.DashI18n.getLang() : "fr";
    const key = `${lang}|` + list.map((f) => `${f.id}=${label(f)}`).join("|");
    if (key !== cardsKey && !editing) {
      cardsKey = key;
      buildCards(list);
    }
    for (const f of list) {
      const card = $("fanGrid").querySelector(`[data-id="${CSS.escape(f.id)}"]`);
      if (!card) continue;
      const m = meta.get(f.id);
      const g = card.querySelector(".gauge");
      D.setSegments(g, (f.rpm || 0) / m.scale);
      D.setReadout(g, fmtNum(f.rpm || 0), D.t("rpm").toUpperCase(), stateText(f));
      card.classList.toggle("is-idle", !(f.rpm > 0));
      const bar = card.querySelector(".fan-pwm i");
      bar.style.width = `${f.pct ?? 0}%`;
      bar.style.setProperty("--c", D.colorAt((f.pct ?? 0) / 100));
      card.querySelector(".fan-pwm b").textContent = f.pct != null ? fmtPct(f.pct) : "—";
      card.querySelector('[data-k="peak"]').textContent = m.peak ? `${fmtNum(m.peak)} ${D.t("rpm")}` : "—";
      card.querySelector('[data-k="scale"]').textContent = `${fmtNum(m.scale)} ${D.t("rpm")}`;
    }
  }

  /** Reliable sensors only: the greyed-out generic ones would draw a meaningless hot line. */
  function trackTemps(temps) {
    const keep = (temps || []).filter((t) => !t.unreliable);
    const ids = new Set(keep.map((t) => t.id));
    for (const id of [...tempHist.keys()]) if (!ids.has(id)) tempHist.delete(id);
    for (const t of keep) {
      const h = tempHist.get(t.id) || [];
      h.push(t.value);
      if (h.length > HISTORY) h.shift();
      tempHist.set(t.id, h);
    }
    return keep;
  }

  function renderTempChart() {
    const temps = (last?.sensors?.temps || []).filter((t) => !t.unreliable && tempHist.has(t.id));
    const top = Math.max(100, ...temps.map((t) => Math.max(...(tempHist.get(t.id) || [0]))));
    D.drawChart(
      $("fanTempChart"),
      temps.map((t, i) => ({ data: tempHist.get(t.id) || [], color: PALETTE[i % PALETTE.length] })),
      { history: HISTORY, max: top },
    );
    $("fanTempLegend").innerHTML = temps
      .map((t, i) => `<i style="--c:${PALETTE[i % PALETTE.length]}"></i>${esc(local(t.name))}`)
      .join(" ");
  }

  function renderChart(list) {
    const top = Math.max(1000, ...list.map((f) => meta.get(f.id).scale));
    D.drawChart(
      $("fanChart"),
      list.map((f, i) => ({ data: hist.get(f.id) || [], color: PALETTE[i % PALETTE.length] })),
      { history: HISTORY, max: top },
    );
  }

  function renderTemps(temps) {
    const groups = new Map();
    for (const t of temps) {
      if (!groups.has(t.group)) groups.set(t.group, []);
      groups.get(t.group).push(t);
    }
    $("fanTemps").innerHTML = [...groups.entries()]
      .map(([g, rows]) =>
        `<h4 class="sensor-group">${esc(groupName(g) || g)}</h4>` +
        rows
          .map((t) => {
            const f = Math.min(1, t.value / 100);
            const flag = t.unreliable
              ? ` <em class="sensor-flag" title="${esc(unreliableHint())}">${esc(D.t("unreliable"))}</em>`
              : "";
            return (
              `<div class="sensor-row${t.unreliable ? " is-unreliable" : ""}"${t.unreliable ? ` title="${esc(unreliableHint())}"` : ""}>` +
              `<div class="top-row"><span class="top-label"><b>${esc(local(t.name))}</b>${flag}</span>` +
              `<span class="top-meta mono">${fmtTemp(t.value)}${t.max ? ` <small>max ${fmtTemp(t.max)}</small>` : ""}</span></div>` +
              `<div class="top-bar"><i style="width:${(f * 100).toFixed(1)}%;--c:${t.unreliable ? "#5a5f6b" : heatAt(t.value)}"></i></div></div>`
            );
          })
          .join("")
      )
      .join("") || `<p class="muted">${esc(D.t("noTemps"))}</p>`;
  }

  function renderVolts(volts) {
    $("fanVolts").innerHTML = volts
      .map((v) => {
        let note = "";
        let warn = false;
        if (/cmos|vbat/i.test(v.name)) {
          warn = v.value < CMOS_LOW_V;
          note = warn ? D.t("cmosLow") : D.t("cmosOk");
        } else if (v.nominal) {
          const dev = (v.value - v.nominal) / v.nominal;
          warn = Math.abs(dev) > RAIL_TOLERANCE;
          note = `${dev >= 0 ? "+" : ""}${D.numFixed(dev * 100, 1)} %`;
        }
        return (
          `<div class="volt-row${warn ? " is-warn" : ""}"><span>${esc(v.name)}</span>` +
          `<b class="mono">${fmtVolt(v.value)}</b><small>${esc(note)}</small></div>`
        );
      })
      .join("") || `<p class="muted">${esc(D.t("noVolts"))}</p>`;
  }

  function hintText(s, admin) {
    if (!s || s.status === "loading" || s.status === "idle") return D.t("sensorsInit");
    if (s.status === "unavailable") return D.t("sensorsDown", { err: s.error || D.t("sensorsUnknown") });
    if (!admin) return D.t("fanAdmin");
    return "";
  }

  function update(res) {
    const s = res.sensors;
    last = res;
    const fans = s?.fans || [];
    for (const f of fans) track(f);
    trackTemps(s?.temps);
    const list = shown(fans);
    const active = fans.filter((f) => f.rpm > 0);
    const fastest = active.reduce((a, f) => (!a || f.rpm > a.rpm ? f : a), null);
    $("fanSideActive").textContent = fans.length ? String(active.length) : "—";
    $("fanSideOf").textContent = fans.length ? D.t("fansOf", { n: fans.length }) : D.t("fansActive");
    $("fanSideTop").textContent = fastest ? `${fmtNum(fastest.rpm)} ${D.t("rpm")}` : "—";
    $("fanSideCpu").textContent = fmtTemp(s?.cpu?.temp);
    $("fanSideGpu").textContent = fmtTemp(res.gpu?.gpus?.[0]?.temp);
    const board = (s?.temps || []).find((t) => t.group === "board" && /system|motherboard|carte/i.test(t.name));
    $("fanSideBoard").textContent = fmtTemp(board?.value);
    if (visible) render(res, list);
  }

  function render(res, list) {
    const s = res.sensors;
    const fans = s?.fans || [];
    const hint = hintText(s, res.admin);
    $("fanHint").hidden = !hint;
    $("fanHint").textContent = hint;
    const chips = [...new Set(fans.filter((f) => f.group === "board").map((f) => f.hw))];
    $("fanMeta").textContent = fans.length
      ? [chips.join(", "), D.t("fanActiveOf", { active: fans.filter((f) => f.rpm > 0).length, n: fans.length })].filter(Boolean).join(" · ")
      : hint || D.t("fanNoneCtrl");
    renderCards(list || shown(fans));
    renderChart(list || shown(fans));
    renderTempChart();
    renderTemps(s?.temps || []);
    renderVolts(s?.voltages || []);
  }

  function startRename(card) {
    const id = card.dataset.id;
    const nameEl = card.querySelector(".fan-name");
    const fan = (last?.sensors?.fans || []).find((f) => f.id === id);
    if (!fan || !nameEl) return;
    editing = true;
    const input = document.createElement("input");
    input.className = "fan-name-input";
    input.maxLength = 32;
    input.value = label(fan);
    input.placeholder = fan.name;
    nameEl.replaceWith(input);
    input.focus();
    input.select();
    const finish = (save) => {
      if (!editing) return;
      editing = false;
      const v = input.value.trim();
      if (save) {
        if (v && v !== fan.name) names[id] = v;
        else delete names[id];
        localStorage.setItem(PREF_NAMES, JSON.stringify(names));
      }
      cardsKey = "";
      if (last) render(last);
    };
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") finish(true);
      else if (e.key === "Escape") finish(false);
    });
    input.addEventListener("blur", () => finish(true));
  }

  $("fanGrid").addEventListener("click", (e) => {
    const btn = e.target.closest(".fan-rename");
    if (btn && !editing) startRename(btn.closest(".fan-card"));
  });
  $("fanGrid").addEventListener("dblclick", (e) => {
    const name = e.target.closest(".fan-name");
    if (name && !editing) startRename(name.closest(".fan-card"));
  });
  $("fanShowEmpty").checked = localStorage.getItem(PREF_EMPTY) === "1";
  $("fanShowEmpty").addEventListener("change", (e) => {
    localStorage.setItem(PREF_EMPTY, e.target.checked ? "1" : "0");
    if (last && visible) render(last);
  });

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => visible && last && render(last));
  document.addEventListener("dash:lang", () => {
    cardsKey = "";
    if (!last) return;
    const fans = last.sensors?.fans || [];
    $("fanSideOf").textContent = fans.length ? D.t("fansOf", { n: fans.length }) : D.t("fansActive");
    const fastest = fans.filter((f) => f.rpm > 0).reduce((a, f) => (!a || f.rpm > a.rpm ? f : a), null);
    $("fanSideTop").textContent = fastest ? `${fmtNum(fastest.rpm)} ${D.t("rpm")}` : "—";
    if (visible) render(last);
  });
  D.fans = { update, setVisible };
})();

/**
 * Copyright (C) 2026 Mr-Aurevo-X
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X
 *
 * Crypto tips dialog and support strip (Discord, crypto), shared by every app.
 * - The addresses come from the host (list_crypto_donations) when it has that API; the host also
 *   copies them (copy_crypto_address reads its own list, never an address from the page).
 *   Without a host API (Tauri app without the pywebview bridge, browser preview) the built-in
 *   FALLBACK_ASSETS list and the clipboard are used.
 * - This file is the only click handler of the strip: it stops the click so that an app's own
 *   handler cannot open the dialog or Discord a second time. Exception: Discord in a Tauri app
 *   without the bridge stays with the app, which opens it through its own command.
 * - XRP and XLM go to personal wallets: no destination tag, no memo.
 */
(function (global) {
  "use strict";

  const NOTE_LABELS = {
    fr: {
      same_as_eth: "même adresse qu’ETH",
      same_as_sol: "même adresse que SOL",
      no_tag: "pas de destination tag",
      no_memo: "pas de mémo",
    },
    en: {
      same_as_eth: "same address as ETH",
      same_as_sol: "same address as SOL",
      no_tag: "no destination tag",
      no_memo: "no memo",
    },
  };
  // Older lists used this name for the XRP note.
  const NOTE_ALIASES = { no_destination_tag: "no_tag" };

  const I18N = {
    fr: {
      title: "Dons crypto",
      blurb:
        "Tips facultatifs pour soutenir le projet. Copie l’adresse depuis ce tableau — jamais depuis une capture d’écran.",
      terms:
        "Dons volontaires : ce n’est pas un prix de licence, ils n’achètent ni support, ni mise à jour, ni droit. Aucun remboursement (une transaction crypto est irréversible). Vérifie l’adresse et le réseau avant d’envoyer.",
      asset: "Actif",
      network: "Réseau",
      address: "Adresse",
      copy: "Copier",
      close: "Fermer",
      copied: "Adresse {symbol} copiée (réseau : {network}). Vérifie l’adresse et le réseau avant d’envoyer.",
      fail: "Copie impossible.",
      empty: "Aucune adresse disponible.",
      btn: "Dons crypto",
    },
    en: {
      title: "Crypto tips",
      blurb:
        "Optional tips to support the project. Copy the address from this table — never from a screenshot.",
      terms:
        "Donations are voluntary: they are not a license fee and buy no support, update or right. No refund (crypto transactions are irreversible). Check the address and the network before you send.",
      asset: "Asset",
      network: "Network",
      address: "Address",
      copy: "Copy",
      close: "Close",
      copied: "{symbol} address copied (network: {network}). Check the address and the network before you send.",
      fail: "Could not copy.",
      empty: "No addresses available.",
      btn: "Crypto tips",
    },
  };

  function lang() {
    const html = (document.documentElement.lang || "fr").toLowerCase();
    return html.startsWith("en") ? "en" : "fr";
  }

  function t(key, vars) {
    let text = (I18N[lang()] || I18N.fr)[key] || key;
    for (const [name, value] of Object.entries(vars || {})) {
      text = text.split("{" + name + "}").join(String(value));
    }
    return text;
  }

  function noteLabel(note) {
    if (!note) return "";
    const key = NOTE_ALIASES[note] || note;
    return (NOTE_LABELS[lang()] || NOTE_LABELS.fr)[key] || "";
  }

  function isTauri() {
    return !!(global.__TAURI__ || global.__TAURI_INTERNALS__);
  }

  // The host API, if it is already there (pywebview, or the Tauri bridge that mimics it).
  function apiNow() {
    return global.pywebview && global.pywebview.api ? global.pywebview.api : null;
  }

  // pywebview injects its API shortly after the page loads: wait for it (2 s at most).
  // A Tauri page has no pywebview: its bridge, if any, is set up before this file runs.
  function ensureApi() {
    const now = apiNow();
    if (now || isTauri()) return Promise.resolve(now);
    return new Promise((resolve) => {
      let tries = 0;
      const done = () => {
        global.removeEventListener("pywebviewready", onReady);
        resolve(apiNow());
      };
      const onReady = () => done();
      global.addEventListener("pywebviewready", onReady);
      const tick = () => {
        if (apiNow() || ++tries > 40) {
          done();
          return;
        }
        setTimeout(tick, 50);
      };
      tick();
    });
  }

  function hasHostList(api) {
    return !!(api && typeof api.list_crypto_donations === "function");
  }

  async function fetchAssets() {
    const api = await ensureApi();
    if (hasHostList(api)) {
      try {
        const res = await api.list_crypto_donations();
        if (res && res.ok && Array.isArray(res.assets)) return res.assets;
      } catch (_) {}
      return [];
    }
    return FALLBACK_ASSETS;
  }

  async function copyToClipboard(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) {}
    try {
      const tmp = document.createElement("textarea");
      tmp.value = text;
      tmp.setAttribute("readonly", "");
      tmp.style.position = "fixed";
      tmp.style.left = "-9999px";
      document.body.appendChild(tmp);
      tmp.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(tmp);
      return !!ok;
    } catch (_) {
      return false;
    }
  }

  // Returns { symbol, network } on success, null on failure. With a host API, only the host copies.
  async function copyAsset(row) {
    const api = await ensureApi();
    if (api && typeof api.copy_crypto_address === "function") {
      try {
        const res = await api.copy_crypto_address(row.id);
        if (res && res.ok) {
          return { symbol: res.symbol || row.symbol || "", network: res.network || row.network || "" };
        }
      } catch (_) {}
      return null;
    }
    if (!row.address) return null;
    return (await copyToClipboard(String(row.address)))
      ? { symbol: row.symbol || "", network: row.network || "" }
      : null;
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs || {})) node.setAttribute(name, value);
    for (const child of children || []) node.appendChild(child);
    return node;
  }

  function ensureDialog() {
    let dlg = document.getElementById("cryptoDialog");
    if (dlg) return dlg;
    const head = el("tr", {}, [
      el("th", { id: "cryptoThAsset" }),
      el("th", { id: "cryptoThNet" }),
      el("th", { id: "cryptoThAddr" }),
      el("th"),
    ]);
    const card = el("div", { class: "crypto-card" }, [
      el("h3", { id: "cryptoTitle" }),
      el("p", { class: "crypto-note", id: "cryptoBlurb" }),
      el("p", { class: "crypto-note", id: "cryptoTerms" }),
      el("div", { class: "crypto-table-wrap" }, [
        el("table", { class: "crypto-table" }, [el("thead", {}, [head]), el("tbody", { id: "cryptoTbody" })]),
      ]),
      el("p", { class: "crypto-toast", id: "cryptoToast", "aria-live": "polite" }),
      el("div", { class: "crypto-actions" }, [el("button", { type: "button", class: "btn", id: "cryptoClose" })]),
    ]);
    dlg = el("dialog", { id: "cryptoDialog", class: "crypto-dialog" }, [card]);
    document.body.appendChild(dlg);
    dlg.querySelector("#cryptoClose").addEventListener("click", () => {
      if (typeof dlg.close === "function") dlg.close();
      else dlg.removeAttribute("open");
    });
    dlg.addEventListener("click", (ev) => {
      if (ev.target === dlg && typeof dlg.close === "function") dlg.close();
    });
    return dlg;
  }

  function applyLabels(dlg) {
    const set = (id, val) => {
      const node = dlg.querySelector("#" + id);
      if (node) node.textContent = val;
    };
    set("cryptoTitle", t("title"));
    set("cryptoBlurb", t("blurb"));
    set("cryptoTerms", t("terms"));
    set("cryptoThAsset", t("asset"));
    set("cryptoThNet", t("network"));
    set("cryptoThAddr", t("address"));
    set("cryptoClose", t("close"));
  }

  function text(value) {
    return document.createTextNode(value == null ? "" : String(value));
  }

  function renderRows(tbody, assets, toast) {
    tbody.replaceChildren();
    if (!assets.length) {
      tbody.appendChild(el("tr", {}, [el("td", { colspan: "4" }, [text(t("empty"))])]));
      return;
    }
    assets.forEach((row) => {
      const meta = el("div", { class: "crypto-meta" }, [
        el("strong", {}, [text(row.symbol || row.id || "")]),
        el("span", {}, [text(row.name || "")]),
      ]);
      const note = noteLabel(row.note);
      if (note) meta.appendChild(el("span", { class: "crypto-note-inline" }, [text(note)]));
      const btn = el("button", { type: "button", class: "crypto-copy-btn" }, [text(t("copy"))]);
      btn.addEventListener("click", async () => {
        const res = await copyAsset(row);
        if (toast) toast.textContent = res ? t("copied", res) : t("fail");
      });
      tbody.appendChild(
        el("tr", {}, [
          el("td", {}, [meta]),
          el("td", {}, [text(row.network || "")]),
          el("td", { class: "crypto-addr" }, [text(row.address || "")]),
          el("td", {}, [btn]),
        ])
      );
    });
  }

  async function open() {
    const dlg = ensureDialog();
    if (dlg.open) return;
    applyLabels(dlg);
    const tbody = dlg.querySelector("#cryptoTbody");
    const toast = dlg.querySelector("#cryptoToast");
    if (toast) toast.textContent = "";
    const assets = await fetchAssets();
    if (tbody) renderRows(tbody, assets, toast);
    if (dlg.open) return;
    if (typeof dlg.showModal === "function") dlg.showModal();
    else dlg.setAttribute("open", "");
    dlg.querySelector("#cryptoClose")?.focus();
  }

  async function openDiscord(api) {
    if (api && typeof api.open_support_url === "function") {
      try {
        await api.open_support_url("discord");
      } catch (_) {}
      return;
    }
    const url = (global.MrAurevoXSupport && global.MrAurevoXSupport.url("discord")) || "";
    if (url) global.open(url, "_blank", "noopener,noreferrer");
  }

  // Capture phase: runs before the app's own listeners on the strip or on the buttons.
  function onStripClick(ev) {
    const btn = ev.target.closest("[data-support]");
    if (!btn || !ev.currentTarget.contains(btn)) return;
    const kind = (btn.dataset.support || "").toLowerCase();
    if (kind === "crypto") {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      open().catch(() => {});
      return;
    }
    if (kind === "discord") {
      const api = apiNow();
      const hostOpens = !!(api && typeof api.open_support_url === "function");
      // A Tauri app without the bridge opens Discord through its own command: leave the click to it.
      if (!hostOpens && isTauri()) return;
      ev.preventDefault();
      ev.stopImmediatePropagation();
      openDiscord(api).catch(() => {});
    }
  }

  function wireSupportStrip(root) {
    const host = root || document;
    host.querySelectorAll(".hub-support").forEach((strip) => {
      if (strip.dataset.cryptoWired === "1") return;
      strip.dataset.cryptoWired = "1";
      strip.addEventListener("click", onStripClick, true);
    });
    host.querySelectorAll('[data-support="crypto"]').forEach((btn) => {
      if (!btn.textContent || /paypal|revolut/i.test(btn.textContent)) {
        btn.textContent = t("btn");
      }
      btn.setAttribute("title", t("btn"));
    });
  }

  const FALLBACK_ASSETS = [
    {
      id: "btc",
      symbol: "BTC",
      name: "Bitcoin",
      network: "Bitcoin",
      address: "bc1ql2wj4spehf2zu40329lspr9a3thzuy9gyy4xm7",
    },
    {
      id: "eth",
      symbol: "ETH",
      name: "Ethereum",
      network: "Ethereum",
      address: "0x21daa0434976FDA8C4Ce6fA494602e734f051e21",
    },
    {
      id: "hype",
      symbol: "HYPE",
      name: "Hyperliquid",
      network: "Hyperliquid (EVM)",
      address: "0x21daa0434976FDA8C4Ce6fA494602e734f051e21",
      note: "same_as_eth",
    },
    {
      id: "sol",
      symbol: "SOL",
      name: "Solana",
      network: "Solana",
      address: "E1MoayFrzC6Phe4g17Qfswub8hk1ytnp8Db8qguqPdv1",
    },
    {
      id: "usdt",
      symbol: "USDT",
      name: "Tether",
      network: "Tron (TRC-20)",
      address: "TKVvKinR4Ksrs2f8AN5NuVeysmizmh42Ch",
    },
    {
      id: "usdc",
      symbol: "USDC",
      name: "USD Coin",
      network: "Solana",
      address: "E1MoayFrzC6Phe4g17Qfswub8hk1ytnp8Db8qguqPdv1",
      note: "same_as_sol",
    },
    {
      id: "bch",
      symbol: "BCH",
      name: "Bitcoin Cash",
      network: "Bitcoin Cash",
      address: "bitcoincash:qrdwzcg372fvahkk0rz7y8mrr0fnaw2ygg5fk6mfke",
    },
    {
      id: "ltc",
      symbol: "LTC",
      name: "Litecoin",
      network: "Litecoin",
      address: "ltc1qmnm2j2nn59ycnhk3x0t33c24fpxlxjxrxha2mj",
    },
    {
      id: "doge",
      symbol: "DOGE",
      name: "Dogecoin",
      network: "Dogecoin",
      address: "D7649yHmrYMCGcfFfoKVxyAAot45HCmAVp",
    },
    {
      id: "xrp",
      symbol: "XRP",
      name: "XRP",
      network: "XRP Ledger",
      address: "rEtVrJSb3BTANFKT2aTCS9jUahp74v3U6K",
      note: "no_tag",
    },
    {
      id: "xlm",
      symbol: "XLM",
      name: "Stellar",
      network: "Stellar",
      address: "GDISSPFVTPNKMVMX5OSNJBLS2DYBMP4ZTBPRSORHWXI4NJHFS5KKSBRN",
      note: "no_memo",
    },
  ];

  global.MrAurevoXCrypto = {
    open: open,
    wire: wireSupportStrip,
    FALLBACK_ASSETS: FALLBACK_ASSETS,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => wireSupportStrip());
  } else {
    wireSupportStrip();
  }
})(typeof window !== "undefined" ? window : globalThis);

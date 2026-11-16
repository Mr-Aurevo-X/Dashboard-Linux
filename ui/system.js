/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Shared 1 s poller for the hardware tabs (CPU, GPU, RAM, fans): one snapshot per tick keeps histories in sync. */
(function () {
  "use strict";

  const D = window.Dash;
  const POLL_MS = 1000;
  const DETAIL_VIEWS = ["cpu", "gpu", "memory", "fans"];
  const VIEWS = [D.cpu, D.gpu, D.memory, D.fans, D.battery];
  let inFlight = false;
  let view = "";

  async function loadInfo() {
    const a = D.api();
    if (!a || !a.system_info) return;
    const res = await a.system_info();
    if (res && res.ok) {
      D.cpu.setInfo(res);
      D.memory.setInfo(res);
    }
  }

  async function tick() {
    const a = D.api();
    if (inFlight || document.hidden || !a || !a.sys_stats) return;
    inFlight = true;
    try {
      const res = await a.sys_stats(view);
      if (res && res.ok) for (const v of VIEWS) v.update(res);
    } catch (_) {
      /* bridge busy — next tick */
    } finally {
      inFlight = false;
    }
  }

  function setTab(tab) {
    view = DETAIL_VIEWS.includes(tab) ? tab : "";
    D.cpu.setVisible(tab === "cpu");
    D.gpu.setVisible(tab === "gpu");
    D.memory.setVisible(tab === "memory");
    D.fans.setVisible(tab === "fans");
    D.battery.setVisible(tab === "battery");
    if (view) tick();
  }

  function boot() {
    loadInfo();
    tick();
    setInterval(tick, POLL_MS);
  }

  D.system = { boot, setTab };
})();

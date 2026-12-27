# Dashboard Linux

A local system dashboard for Linux: CPU, GPU, RAM, fans, storage, battery, network and live connections, in one window with the Void Glow theme. Same interface as the Windows Dashboard, rendered by GTK 4 and WebKitGTK. No account, no telemetry.

[![Latest release](https://img.shields.io/github/v/release/MrAurevo/Dashboard-Linux?style=flat-square&label=&color=e53935)](https://github.com/MrAurevo/Dashboard-Linux/releases/latest)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue?style=flat-square)](LICENSE)
![Platform: Linux (Flatpak)](https://img.shields.io/badge/platform-Linux%20%28Flatpak%29-informational?style=flat-square)

![Dashboard: main window](docs/screenshots/dashboard.png)

*Main window. Example screenshot: all the data shown is made up, nothing in it is real.*

## Features

Dashboard reads sensors, it never steers them: no fan speed, clock or voltage is ever written. It needs no root.

- **CPU**: usage, frequency and temperature gauges with a 60 s history; per-core grid; processes, threads, file descriptors, run queue, context switches, interrupts; specifications; top 12 processes, which you can end (two-click confirm, your own processes only).
- **RAM**: used and committed memory, physical breakdown, reclaimable and unreclaimable slab, zram, page faults; modules (slot, type, speed, part number, ranks) from udev; top processes.
- **GPU**: NVIDIA through NVML; AMD and Intel through the kernel (DRM: `amdgpu`, `i915`, `xe`, and hwmon). Usage, temperature, VRAM, clocks, fan, power, PCIe, video engines, clock limiters, processes using the GPU. Several GPUs: selector under the title. A missing counter is greyed out, not an error.
- **Fans**: one gauge per motherboard or GPU fan (RPM and PWM %), renamable; every hwmon temperature and voltage with its history.
- **Storage**: one gauge per volume, live read / write rate, bus and model, SMART health and temperature through UDisks2 (NVMe and SATA).
- **Battery** (laptops): charge and health, power, remaining time, voltage, cycles.
- **Network**: per-adapter receive / send gauges, totals, link speed, IPv4 / IPv6 / MAC; virtual adapters (VPN, Docker, bridges) on demand.
- **Connections**: active TCP / UDP connections per program, per-connection rates from the kernel's socket counters (netlink `sock_diag`, no packet capture), country and operator from the bundled DB-IP Lite databases, host names by reverse DNS only if you turn that option on (off by default), alerts (blocklist, new program, threshold), importable blocklist.
- **PRIVATE** mode hides IP, MAC and host names on every tab. FR | EN switch in the sidebar.
- Optional update check, **off by default**: a banner when a newer release exists. Nothing is downloaded.

## Install (Flatpak)

Linux releases are Flatpak only: download `Dashboard.flatpak` from [Dashboard-Linux](https://github.com/MrAurevo/Dashboard-Linux/releases/latest), then install it. Tested on CachyOS; built for any distribution with Flatpak (Mint, Fedora, Ubuntu, Debian, Arch…). Flathub only provides the GNOME runtime.

```sh
flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user Dashboard.flatpak
flatpak run io.github.mraurevox.Dashboard
```

To update, install the newer `Dashboard.flatpak` the same way.

Requirements: Flatpak, and `python3` 3.10 or later on the host, so that the sensor agent sees every process. Without it, Dashboard falls back to an agent inside the sandbox that only sees its own processes.

### Flatpak permissions

| Permission | Why |
| --- | --- |
| `--talk-name=org.freedesktop.Flatpak` | Starts the sensor agent on the host (`flatpak-spawn --host`): the sandbox's PID namespace would only show the app's own processes. |
| `--share=network` | The optional update check (made by the window, inside the sandbox) and reverse DNS for the fallback agent. The host agent does not depend on it. |
| `--system-talk-name=org.freedesktop.UDisks2` | SMART data, for the fallback agent only. |
| `--device=dri`, `wayland`, `fallback-x11`, `ipc` | WebKit rendering. |

`org.freedesktop.Flatpak` lets the app run commands on the host, so the sandbox no longer protects the host from Dashboard. Mission Center and Resources make the same choice, which a full system monitor cannot avoid. It is also why this package is not on Flathub.

### Differences from Windows

- Closing a connection needs root (`ss -K`): the button stays disabled.
- Motherboard fans and voltages need the controller's kernel module (`sudo sensors-detect`, then `nct6775`, `it87`…). Without it, the Fans tab says so.
- CPU package power (RAPL) is root-only: shown as "—".
- "File descriptors" replace handles, "Running" (scheduler run queue) replaces system calls/s, "Slab" replaces the paged / non-paged pools.

## Privacy

Everything runs on your computer. Mr-Aurevo-X runs no server for Dashboard and collects nothing.

- Update check (**off by default**, a box in the sidebar and in About): one HTTPS request to `api.github.com` at startup. GitHub sees your IP address and the app name.
- Connections tab: optional reverse DNS lookups of remote IPs through your system's resolver (**off by default**, a box on that tab). When on, it sends the IP addresses of your connections to your DNS server.
- Local files: `~/.var/app/io.github.mraurevox.Dashboard/data/dashboard/` (language, update check, blocklist, window settings). `flatpak uninstall --delete-data io.github.mraurevox.Dashboard` erases everything.

Full details: [PRIVACY.md](PRIVACY.md).

## Build from source

Requirements: `flatpak`, `flatpak-builder` and the Flathub remote.

```sh
./build-flatpak.sh          # builds and installs for the current user
./build-flatpak.sh bundle   # also writes Dashboard.flatpak
flatpak run io.github.mraurevox.Dashboard
```

The manifest is `io.github.mraurevox.Dashboard.yml` (GNOME runtime 51).

Run from the source tree, without packaging: `./Lancer.sh`. It uses the host Python if WebKitGTK 6 is installed (`webkitgtk-6.0` on Arch / CachyOS, `gir1.2-webkit-6.0` on Debian / Mint), otherwise the `org.gnome.Platform//51` Flatpak runtime.

Country and operator data in a source checkout: `python3 tools/fetch_geo.py` downloads the DB-IP Lite files pinned in the manifest (same URL and SHA-256) into `data/geo`. Without them, the Connections tab shows no country.

DB-IP publishes one edition a month and removes the old ones, so the pinned month stops downloading after a while and the build fails with a 404. `python3 tools/fetch_geo.py --update` pins the current month (or `--update YYYY-MM`): it downloads both files, checks them, and rewrites the month and SHA-256 in the manifest and the month in `THIRD_PARTY_NOTICES.md`. Review the diff before you build.

Tests:

```sh
PYTHONPATH=src python3 -m pytest -q tests
```

`tests/ui_probe.py` opens the real window, visits every tab, About, the legal documents and the FR / EN switch, and prints the visible text and any JavaScript error. The command is in the file's header.

### Architecture

- `src/dashboard/shell.py`: GTK 4 / WebKitGTK window and the JS bridge (`window.pywebview.api`, through WebKit message handlers; no local server, no open port), HTML title bar, blocklist import.
- `src/dashboard/agent.py`: sensor agent, JSON-lines RPC on stdin / stdout with a method allow-list, standard library only (Python ≥ 3.10).
- `src/dashboard/api.py`: the methods the interface calls (same names and shapes as the Windows `Api`).

Sources of the readings, without root: `/proc`, sysfs (cpufreq, hwmon, DRM, power_supply), udev (DMI, memory modules, PCI names), NVML for NVIDIA, UDisks2 for SMART, netlink `sock_diag` for connections and their rates.

## Support the project

If Dashboard is useful to you, you can support the author: https://mraurevo.com/#support. Donations are voluntary, not a license fee, and buy no support, update or right; see [TERMS.md](TERMS.md).

## Security

Please report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Contributing

Issues are welcome (bugs, ideas); pull requests are not accepted.

## Disclaimer

> [!IMPORTANT]
> **Provided as is, without warranty of any kind.** You use it at your own risk. To the extent permitted by law, the author is not liable for any damage or loss of data.
>
> **The only official downloads are the [releases of this repository](https://github.com/MrAurevo/Dashboard-Linux/releases).** The author is not responsible for copies, modified versions or downloads offered anywhere else.

## License

Dashboard Linux is free software under the GNU General Public License, version 3 or later: GPL-3.0-or-later, see [LICENSE](LICENSE) and [NOTICE](NOTICE) (unofficial French summary: [LICENSE.fr.md](LICENSE.fr.md)). Third-party components and data are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); name and logo in [TRADEMARK.md](TRADEMARK.md); terms of use in [TERMS.md](TERMS.md).

Version 0.7.0 and earlier were released under the PolyForm Noncommercial License 1.0.0 and stay under that license.

Dashboard is provided as is, without warranty of any kind. Hardware readings depend on your hardware and its drivers, and may be missing or wrong.

<a href="https://db-ip.com">IP Geolocation by DB-IP</a>: the country and operator databases are DB-IP Lite, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They are fetched from `download.db-ip.com` when the Flatpak is built (URL and SHA-256 pinned in the manifest), never by the app.

---

https://mraurevo.com

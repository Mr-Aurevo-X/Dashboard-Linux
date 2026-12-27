# Changelog

## 0.8.4 (2026-12-27)

0.8.3 was never published: its changes are listed here.

- **Export a diagnostic** (bottom bar): saves a `.json` report of what the app sees on this PC (DMI model, hwmon chips and their raw files, DRM cards, NVML return codes, the sensors and GPUs shown), to send when a value is missing or wrong. No serial number, UUID, `unique_id`, user name, home path or host name: these are left out or replaced by `<redacted>`. You choose where to save; the folder opens afterwards.
- GPU: shared memory (GTT on amdgpu) gets its own tile and spec row.
- Connections: the K-9 button is gone (K-9 is not published).
- Interface: every value from the system (process names, GPU names, addresses, colours) is escaped before it reaches the page.
- Window: resize edges, maximised state and centred dialogs, as on Windows.
- Wording: "Plage de travail" (FR), "Legal notice" and "Notices" (EN); unused texts removed.
- Crypto tips: same window as the Windows app (asset, network and address).
- English mode: texts from the engine (GPU engines and limits, network adapters, sensors, cache sizes, error messages) and the file dialogs are now in English too.
- The processor, memory and graphics card names stay in place when you switch language or open About.
- Update check: keeps working after the repository moves from `Mr-Aurevo-X` to `MrAurevo`. Only links to this app's own releases under these two owners are accepted.
- The title bar shows the app name and its version. The author is displayed as Mr-Aurevo.

## 0.8.2 (2026-12-13)

- IP geolocation: DB-IP Lite Country and ASN (CC BY 4.0) replace MaxMind GeoLite2. The databases are fetched from `download.db-ip.com` when the Flatpak is built (URL and SHA-256 pinned in the manifest) and are no longer stored in the repository. The app makes no new network call. Attribution in About, the Connections tab, `THIRD_PARTY_NOTICES.md` and the README.
- Reverse DNS (host names in the Connections tab) is now **off by default**. When you turn it on, it sends the IP addresses of your connections to your DNS server. Existing settings that never changed this option are now off. The choice is saved in `settings.json` and enforced by the app window, not only by the page.
- Terms: Belgian law, subject to the mandatory consumer protection rules of the user's country (same wording in `TERMS.md` and in the app).

## 0.8.1 (2026-12-13)

- Licence: GPL-3.0-or-later (previously PolyForm Noncommercial; 0.7.0 and earlier stay under PolyForm). Legal files aligned with the Windows Dashboard; licences installed in `/app/share/licenses/io.github.mraurevox.Dashboard`.
- Runtime: GNOME 51 (GNOME 49 is end-of-life).
- Update check: off by default (opt-in), runs off the GTK main loop, and checks this repository's own releases. Nothing is downloaded.
- GPU: shows the real source (NVML or DRM / hwmon) instead of a Windows label.
- Temperatures: hwmon sensors sharing one label on the same chip are now told apart (`temp3`, `temp7`…).
- Linux wording fixed where Windows texts remained (kernel memory, IPv6, connections, GPU, About).
- New icon in the style of the hub apps.
- Releases and source now live in one repository: Mr-Aurevo-X/Dashboard-Linux.
- Tests for sensors, netlink parsing, the host agent, the JS/Python bridge and the legal files.

## 0.8.0 (2026-11-30)

- FR / EN language switch; read-only GitHub update check.

## 0.7.0 (2026-11-16)

- First Flatpak release.

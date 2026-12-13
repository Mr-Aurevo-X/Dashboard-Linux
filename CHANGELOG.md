# Changelog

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

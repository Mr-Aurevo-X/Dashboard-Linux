# Terms of use — Dashboard Linux

Publisher: Mr-Aurevo-X
Product: Dashboard (Linux, Flatpak `io.github.mraurevox.Dashboard`)
Copyright (C) 2026 Mr-Aurevo-X

## 1. License

Dashboard is free software under the GNU General Public License v3.0 or later (`LICENSE`). You may use, study, change and share it under that license. These terms describe how the official builds work; they add no restriction to the GPL.

Official builds: the Flatpak bundle `Dashboard.flatpak` on https://github.com/Mr-Aurevo-X/Dashboard-Linux/releases. Linux releases are Flatpak only. Source code: https://github.com/Mr-Aurevo-X/Dashboard-Linux.

Versions published before this change (0.7.0 and earlier) stay under the PolyForm Noncommercial License 1.0.0 they were released with.

## 2. No warranty

THE SOFTWARE IS PROVIDED AS IS, WITHOUT WARRANTY OF ANY KIND (GPL sections 15 and 16).

Dashboard reads hardware sensors from the Linux kernel (`/proc`, sysfs: hwmon, DRM, power_supply), from NVML for NVIDIA cards and from UDisks2 for SMART. Temperatures, fans, voltages and counters depend on your hardware and its drivers: they can be missing or wrong. A missing sensor is a missing reading, not a promised value. You run the program at your own risk. Dashboard never writes to sensors: it never changes fan speeds, clocks or voltages.

## 3. No updates guaranteed

The publisher has no obligation to ship future versions, fixes or maintenance. Dashboard never downloads or installs anything by itself. If you turn the option on (it is off by default), it says at startup that a newer GitHub release exists and links to its page. You install a newer build yourself.

## 4. Local actions

Ending a process takes a second click and sends it SIGTERM. It only works on your own processes, and system processes and Dashboard itself are refused. Closing a connection needs root on Linux, so that button stays disabled. These actions stay on this computer.

To see every process, the Flatpak starts its sensor agent on the host (`flatpak-spawn --host`, permission `org.freedesktop.Flatpak`). The Flatpak sandbox therefore does not isolate Dashboard from your system. This is the same choice as other full system monitors.

## 5. Optional support

Discord and crypto donations are voluntary. A donation is not a license fee: it buys no support, no update and no right. Crypto transactions cannot be reversed, so there is no refund. Check the address and the network before you send anything.

## 6. Contributions

Issues (bugs, ideas) are welcome on GitHub. Pull requests are not accepted. Security issues: private report, see `SECURITY.md`.

## 7. Governing law

Belgian law, subject to the mandatory consumer protection rules of the user's country. Nothing in these terms limits the rights the GPL gives you.

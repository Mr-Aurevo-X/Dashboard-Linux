# Privacy policy — Dashboard Linux

Publisher: Mr-Aurevo-X · Product: Dashboard (Linux, Flatpak `io.github.mraurevox.Dashboard`)
Copyright (C) 2026 Mr-Aurevo-X

## 1. Collection by the publisher: none
Mr-Aurevo-X runs no server for Dashboard and collects no personal data. No account, no analytics, no crash reports, no usage upload. Rights that assume a file held by the publisher do not apply, because there is none.

## 2. What stays on this computer
Everything runs locally (Python, GTK 4, WebKitGTK). Counters, sensors, the kernel's per-socket byte counters (netlink `sock_diag`, no packet capture) and the GeoLite2 lookups (country, ASN) never leave the computer. The Connections tab reads the socket tables only while it is open, and nothing from it is stored.

Stored on disk, in Dashboard's own data folder (following the XDG base directories):
- Flatpak: `~/.var/app/io.github.mraurevox.Dashboard/data/dashboard/`
- Run from source: `$XDG_DATA_HOME/dashboard/` (usually `~/.local/share/dashboard/`)

That folder holds:
- `settings.json`: language and the update-check box. It belongs to Dashboard only and is not shared with other apps.
- `blacklist.txt`: the IP blocklist you imported, if any.
- `webkit/`: the window engine's working files and the display settings it keeps (tab, alert threshold, host-name option, fan names, PRIVATE mode, units). No web browsing happens in it.

To erase everything: `flatpak uninstall --delete-data io.github.mraurevox.Dashboard`, or delete the folder above.

## 3. Network connections
- "Check for updates" (**unticked by default**): when you tick it, at startup, one HTTPS request to `api.github.com` for the latest release of https://github.com/Mr-Aurevo-X/Dashboard-Linux-Releases. GitHub (Microsoft) receives your IP address and the app name. Nothing is downloaded. Unticked: no request.
- Connections tab, host-name option (on by default, can be turned off on that tab): reverse DNS lookups of the remote IPs through the DNS resolver your system uses.
- Clicks only: the release page (github.com) and Discord (discord.com) open in your browser. Crypto donations only copy an address to the clipboard.
- Installing or building, not the app: `flatpak` downloads the GNOME runtime from Flathub; `build-flatpak.sh` does the same when you build from source.
- The GeoLite2 databases ship with the app. Dashboard never contacts MaxMind.

## 4. Contact
GitHub: https://github.com/Mr-Aurevo-X/Dashboard-Linux (issues)
Discord (optional): https://discord.com/users/406891052516114442

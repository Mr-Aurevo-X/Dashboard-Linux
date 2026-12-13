# Privacy policy — Dashboard Linux

Publisher: Mr-Aurevo-X · Product: Dashboard (Linux, Flatpak `io.github.mraurevox.Dashboard`)
Copyright (C) 2026 Mr-Aurevo-X

## 1. Collection by the publisher: none
Mr-Aurevo-X runs no server for Dashboard and collects no personal data. No account, no analytics, no crash reports, no usage upload. Rights that assume a file held by the publisher do not apply, because there is none.

## 2. What stays on this computer
Everything runs locally (Python, GTK 4, WebKitGTK). Counters, sensors, the kernel's per-socket byte counters (netlink `sock_diag`, no packet capture) and the DB-IP Lite lookups (country, ASN) never leave the computer. The Connections tab reads the socket tables only while it is open, and nothing from it is stored.

Stored on disk, in Dashboard's own data folder (following the XDG base directories):
- Flatpak: `~/.var/app/io.github.mraurevox.Dashboard/data/dashboard/`
- Run from source: `$XDG_DATA_HOME/dashboard/` (usually `~/.local/share/dashboard/`)

That folder holds:
- `settings.json`: language, the update-check box and the host-name option. It belongs to Dashboard only and is not shared with other apps.
- `blacklist.txt`: the IP blocklist you imported, if any.
- `webkit/`: the window engine's working files and the display settings it keeps (tab, alert threshold, fan names, PRIVATE mode, units). No web browsing happens in it.

To erase everything: `flatpak uninstall --delete-data io.github.mraurevox.Dashboard`, or delete the folder above.

## 3. Network connections
- "Check for updates" (**unticked by default**): when you tick it, at startup, one HTTPS request to `api.github.com` for the latest release of https://github.com/Mr-Aurevo-X/Dashboard-Linux. GitHub (Microsoft) receives your IP address and the app name. Nothing is downloaded. Unticked: no request.
- Connections tab, "Host names (reverse DNS)" option (**off by default**): when you turn it on, Dashboard looks up the name of each remote IP through the DNS resolver your system uses, so it sends the IP addresses of your connections to your DNS server (your ISP, your router, or the resolver you configured). Off: no reverse DNS lookup at all. Settings from before version 0.8.2 where you never changed this option are now off.
- Clicks only: the release page (github.com) and Discord (discord.com) open in your browser. Crypto donations only copy an address to the clipboard.
- Installing or building, not the app: `flatpak` downloads the GNOME runtime from Flathub; `build-flatpak.sh` does the same when you build from source.
- The DB-IP Lite databases (country, ASN) ship with the app; they are fetched when the Flatpak is built, not at run time. Dashboard never contacts DB-IP.

## 4. Contact
GitHub: https://github.com/Mr-Aurevo-X/Dashboard-Linux (issues)
Discord (optional): https://discord.com/users/406891052516114442

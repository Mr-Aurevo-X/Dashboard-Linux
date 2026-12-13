# Third-party notices — Dashboard Linux

Dashboard is free software under the GNU General Public License v3.0 or later
(see `LICENSE`). The components and data below ship with it, or are provided
by the Flatpak runtime it runs on. Each one keeps its own license; this file
does not relicense any of them.

## 1. Bundled in the Flatpak (`/app/share/dashboard`)

### Fonts (`ui/fonts`) — SIL Open Font License 1.1

Full text with the copyright lines: `ui/fonts/OFL.txt` · https://openfontlicense.org

- **Outfit** — Copyright 2021 The Outfit Project Authors (https://github.com/Outfitio/Outfit-Fonts) — `ui/fonts/outfit-latin-*-normal.woff2`
- **JetBrains Mono** — Copyright 2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono) — `ui/fonts/jetbrains-mono-latin-*-normal.woff2`

The woff2 files are a Latin subset (a modified version in the OFL sense:
subset and format). The upstream headers declare no Reserved Font Name.

### IP geolocation data (`data/geo`) — DB-IP Lite

[IP Geolocation by DB-IP](https://db-ip.com).

- Files: `/app/share/dashboard/data/geo/dbip-country-lite.mmdb` and
  `dbip-asn-lite.mmdb` (DB-IP Lite Country and ASN, monthly edition 2026-12,
  unmodified; renamed without the month).
- License: Creative Commons Attribution 4.0 International (CC BY 4.0),
  https://creativecommons.org/licenses/by/4.0/. The data is not covered by
  the GPL.
- Source: https://db-ip.com/db/lite.php. The Flatpak manifest fetches the
  `.mmdb.gz` files from `download.db-ip.com` at build time, pinned by URL and
  SHA-256; they are not stored in this repository. The app never downloads
  them and never contacts DB-IP.
- DB-IP states that part of its data comes from GeoNames
  (https://www.geonames.org, CC BY 3.0).
- The data is provided by DB-IP without warranty; country and operator may be
  wrong.

## 2. Provided by the Flatpak runtime, not bundled

Dashboard runs on the GNOME runtime (`org.gnome.Platform//51`) from Flathub,
installed separately by Flatpak. Main components it uses:

| Component | License | Source |
|---|---|---|
| Python 3 | PSF-2.0 | https://www.python.org |
| PyGObject | LGPL-2.1-or-later | https://gitlab.gnome.org/GNOME/pygobject |
| GTK 4, GLib, GIO | LGPL-2.1-or-later | https://gitlab.gnome.org/GNOME/gtk |
| WebKitGTK | LGPL-2.1 and BSD-2-Clause | https://webkitgtk.org |

The runtime's full license list ships with it (`/usr/share/licenses` in the
runtime). Their licenses are those of their publishers.

## 3. On the host, not included

- **python3** 3.10 or later, for the sensor agent run on the host.
- **NVIDIA driver** (NVML, `libnvidia-ml.so`), only for NVIDIA cards. Dashboard
  loads it if present; it is never shipped.
- **UDisks2**, for SMART data, and the **kernel modules** for AMD, Intel and
  motherboard sensors (`amdgpu`, `i915`, `xe`, `nct6775`, `it87`…).

Their licenses are those of their publishers.

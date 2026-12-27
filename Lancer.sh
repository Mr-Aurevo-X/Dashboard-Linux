#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Dev launch from the source tree: host Python if WebKitGTK 6 is installed, else the GNOME Flatpak runtime.
set -eu
cd "$(dirname "$0")"
src="$PWD/src"

if python3 -c 'import gi; gi.require_version("WebKit", "6.0"); from gi.repository import WebKit' 2>/dev/null; then
  PYTHONPATH="$src${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m dashboard "$@"
fi

if flatpak info org.gnome.Platform//51 >/dev/null 2>&1; then
  exec flatpak run --socket=session-bus --share=network --share=ipc --socket=wayland --socket=fallback-x11 \
    --device=dri --filesystem="$PWD" --filesystem=host:ro --env=PYTHONPATH="$src" \
    --command=python3 org.gnome.Platform//51 -m dashboard "$@"
fi

echo "WebKitGTK 6 introuvable : installe webkitgtk-6.0 (Arch) / gir1.2-webkit-6.0 (Debian, Mint)," >&2
echo "ou le runtime : flatpak install --user flathub org.gnome.Platform//51" >&2
exit 1

#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Build and install the Flatpak for the current user. Optional: ./build-flatpak.sh bundle -> Dashboard.flatpak
set -eu
cd "$(dirname "$0")"
app=io.github.mraurevox.Dashboard
flatpak install --user -y --noninteractive flathub org.gnome.Platform//51 org.gnome.Sdk//51
if ! flatpak-builder --user --install --force-clean --repo=.repo build-dir "$app.yml"; then
  echo "Échec du build. Si un fichier dbip-*.mmdb.gz est introuvable (404) : DB-IP retire les anciens mois." >&2
  echo "Fixer le mois courant : python3 tools/fetch_geo.py --update, relire le diff, puis relancer." >&2
  exit 1
fi
if [ "${1:-}" = "bundle" ]; then
  flatpak build-bundle .repo Dashboard.flatpak "$app"
  echo "Paquet : $PWD/Dashboard.flatpak (flatpak install --user Dashboard.flatpak)"
fi
echo "Installé. Lancer : flatpak run $app"

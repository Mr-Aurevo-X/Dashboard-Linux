#!/bin/sh
# Build and install the Flatpak for the current user. Optional: ./build-flatpak.sh bundle -> Dashboard.flatpak
set -eu
cd "$(dirname "$0")"
app=io.github.mraurevox.Dashboard
flatpak install --user -y --noninteractive flathub org.gnome.Platform//49 org.gnome.Sdk//49
flatpak-builder --user --install --force-clean --repo=.repo build-dir "$app.yml"
if [ "${1:-}" = "bundle" ]; then
  flatpak build-bundle .repo Dashboard.flatpak "$app"
  echo "Paquet : $PWD/Dashboard.flatpak (flatpak install --user Dashboard.flatpak)"
fi
echo "Installé. Lancer : flatpak run $app"

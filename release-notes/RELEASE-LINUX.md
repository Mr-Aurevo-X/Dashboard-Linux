# Publier une version depuis Linux

La version est déjà préparée sous Windows (commit et tag locaux). Sous Linux, depuis ce dossier :

```sh
# 1. Tests (tous doivent passer sous Linux)
PYTHONPATH=src python3 -m unittest discover -s tests

# 2. Construire, installer et essayer l'app (bouton « Exporter un diagnostic »)
./build-flatpak.sh bundle
flatpak run io.github.mraurevox.Dashboard

# 3. Publier (commit + tag, puis release GitHub avec le paquet)
V=$(cat VERSION)
git push origin main "v$V"
gh release create "v$V" Dashboard.flatpak -R Mr-Aurevo-X/Dashboard-Linux \
  --title "v$V" --notes-file "release-notes/v$V.md"
```

# Dashboard Linux — Mr-Aurevo-X

Portage Linux du Dashboard Windows : même interface Void Glow (`ui/`, HTML/JS), rendue dans une fenêtre
GTK4 + WebKitGTK 6, avec un backend Python qui expose les mêmes méthodes `pywebview.api` et les mêmes formes
de données. Onglets : CPU, GPU, RAM, ventilateurs/températures, stockage (SMART), batterie, réseau, connexions.

Licence : PolyForm Noncommercial 1.0.0, comme le Dashboard Windows. Ce n'est pas une licence acceptée par
Flathub : installation locale (ou paquet `.flatpak`), pas le store.

## Installer (Linux, Flatpak)

Mint, CachyOS, Fedora, Ubuntu, Debian, Arch. Flathub ne sert que le runtime GNOME.

```sh
flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user https://github.com/Mr-Aurevo-X/Dashboard-Linux-Releases/releases/latest/download/Dashboard.flatpak
flatpak run io.github.mraurevox.Dashboard
```

L'hôte doit avoir `python3` 3.10 ou plus pour que le moniteur voie tous les processus.
Mettre à jour : relancer la même commande `flatpak install`.

## Construire depuis les sources

Prérequis : `flatpak`, `flatpak-builder` et Flathub.

```sh
./build-flatpak.sh          # construit et installe pour l'utilisateur
./build-flatpak.sh bundle   # produit Dashboard.flatpak
```

## Lancer depuis les sources

```sh
./Lancer.sh
```

Utilise le Python de l'hôte si WebKitGTK 6 est installé (`webkitgtk-6.0` sur Arch/CachyOS,
`gir1.2-webkit-6.0` sur Debian/Mint), sinon le runtime Flatpak `org.gnome.Platform//51`.

## Langue et mises à jour (0.8.0)

L’interface se traduit depuis la barre (FR | EN). La préférence est dans le dossier de données de Dashboard (`settings.json`), sur cette machine.

La case est décochée par défaut : aucun appel réseau tant qu'on ne la coche pas. Si elle est cochée, le programme lit la dernière release de `Mr-Aurevo-X/Dashboard-Linux-Releases` (GET seulement, pas de téléchargement) et affiche un bandeau. Le dépôt de releases est privé tant que le Flatpak 0.8.0 n’est pas testé : l’appel répond alors une erreur et aucun bandeau ne s’affiche. AMD et Intel sont lus par le noyau (DRM : `amdgpu`, `i915`, `xe`). NVIDIA passe par NVML. Ce n’est pas le code LibreHardwareMonitor de la version Windows.

## Architecture

- `src/dashboard/shell.py` : fenêtre GTK4/WebKit, pont JS (`window.pywebview.api`), barre de titre HTML
  (déplacement et redimensionnement natifs via `Gdk.Toplevel`), import de liste noire (sélecteur de fichiers).
- `src/dashboard/agent.py` : collecteur de mesures, RPC JSON-lines sur stdin/stdout, liste blanche de méthodes,
  bibliothèque standard uniquement (Python ≥ 3.10).
- `src/dashboard/api.py` : les méthodes appelées par l'interface (mêmes noms et formes que l'`Api` Windows).

Sources des mesures, sans root : `/proc`, sysfs (cpufreq, hwmon, DRM, power_supply), udev (DMI, barrettes,
noms PCI), NVML pour NVIDIA, UDisks2 pour SMART, netlink `sock_diag` pour les connexions et leurs débits
(compteurs TCP par socket, sans capture de paquets).

## Permissions Flatpak

| Permission | Pourquoi |
| --- | --- |
| `--talk-name=org.freedesktop.Flatpak` | lance l'agent sur l'hôte (`flatpak-spawn --host`). Dans le bac à sable, l'espace de PID isolé ne montre que les processus de l'app. |
| `--share=network` | vérification GitHub des releases (case À propos, faite par la fenêtre dans le bac à sable) et DNS inverse de l'agent de secours. L'agent hôte n'en dépend pas. |
| `--device=dri`, `wayland`, `fallback-x11`, `ipc` | affichage WebKit. |
| `--system-talk-name=org.freedesktop.UDisks2` | SMART en mode de secours (agent dans le bac à sable si l'hôte n'a pas `python3` ≥ 3.10 ; il ne voit alors que ses propres processus et volumes). |

`--talk-name=org.freedesktop.Flatpak` permet de lancer des commandes sur l'hôte : le bac à sable ne protège
donc plus l'hôte de l'application. C'est le même choix que Mission Center ou Resources, inévitable pour un
moniteur système complet, et la raison pour laquelle ce paquet reste hors Flathub.

## Écarts avec Windows

- Couper une connexion demande root (`ss -K`) : bouton désactivé.
- Ventilateurs et tensions carte mère : il faut le module du contrôleur (`sudo sensors-detect`, puis
  `nct6775`, `it87`…). Sans lui, l'onglet l'indique.
- Puissance CPU (RAPL) réservée à root : affichée « — ».
- « Descripteurs » remplace les handles, « En exécution » (file d'attente du planificateur) remplace les
  appels système/s, « Slab » remplace les pools paginé/non paginé.
- Pas de K-9 sous Linux.

## Tests

```sh
PYTHONPATH=src python3 -m pytest -q tests
```

`tests/ui_probe.py` ouvre la vraie fenêtre, parcourt chaque onglet et affiche le texte visible et les erreurs JS
(commande dans l'en-tête du fichier).

## Données tierces

This product includes GeoLite2 data created by MaxMind, available from <https://www.maxmind.com>.

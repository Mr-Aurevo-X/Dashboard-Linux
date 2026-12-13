# Audit Dashboard Linux — branche `verif/linux-audit` (13/12/2026)

Point de départ : `master` @ `603e8b5` (v0.8.0). Machine de test : CachyOS, noyau 7.3, Ryzen 7 5700X,
RTX 4060 (pilote 620.85.02, NVML), carte mère MSI (NCT6687D), 2 × 16 Go DDR4, NVMe MSI M450, RTL8125.
Pas de batterie (poste fixe).

## 1. Build et lancement (vérifiés en lançant)

| Étape | Résultat |
| --- | --- |
| `./build-flatpak.sh bundle` sur `master` (GNOME 49) | OK : paquet `Dashboard.flatpak` de 6,4 Mo, installé en 0.8.0. Flatpak signale que **GNOME 49 est en fin de vie depuis le 18/10/2026**. |
| `./build-flatpak.sh bundle` sur cette branche (GNOME 51) | OK (`EXIT 0`) : paquet de 6,5 Mo installé par `flatpak install --user --reinstall Dashboard.flatpak` (runtime `org.gnome.Platform/x86_64/51`). Les licences sont présentes dans `/app/share/licenses/…`. La sonde UI passe les 8 onglets, À propos, les 8 documents légaux et FR/EN, sans erreur JS ; la source GPU affichée est NVML. Le raccourci de bureau lance l'app en mode agent hôte. |
| `./Lancer.sh` | Sur CachyOS, WebKitGTK 6 n'est pas installé côté hôte, donc le script passe par le runtime Flatpak (mode développeur). |
| `tests/ui_probe.py` dans le Flatpak installé | Les 8 onglets, la boîte À propos, les 8 documents légaux et la bascule FR/EN fonctionnent, **sans aucune erreur JS**. |

Écrans vérifiés avec les capteurs réels (lecture seule) :
- **CPU** : modèle, 8 cœurs / 16 threads, fréquence, Tctl/CCD, processus, compteurs.
- **GPU** : RTX 4060 via NVML (utilisation, température, VRAM, fréquences, ventilateur, P-state, limiteurs, processus).
- **RAM** : composition, deux barrettes Corsair (SMBIOS via udev), top processus.
- **Ventilateurs** : NCT6687D, 2 ventilateurs actifs sur 10, PWM, températures, tensions VSB/VBAT.
- **Stockage** : 3 volumes, SMART NVMe (vie 97 %, To écrits, heures), débits.
- **Batterie** : onglet masqué, ce qui est correct puisque le poste n'a pas de batterie. La batterie est testée sur un faux sysfs.
- **Réseau** : 4 adaptateurs, débits, IPv4/IPv6, MAC, vitesse du lien.
- **Connexions** : 148 connexions, GeoLite2 (pays et ASN), services, alertes, liste noire.

## 2. Corrigé sur cette branche

1. **Runtime GNOME 49 (fin de vie) remplacé par 51** dans le manifest, `build-flatpak.sh`, `Lancer.sh` et le README.
2. **Vérification GitHub désactivée par défaut (opt-in)**, sur décision produit. Une clé absente vaut « désactivé », y compris dans un ancien `settings.json`. Les cases sont décochées au premier lancement. README, confidentialité et CGU FR/EN sont mis à jour. Un test couvre ce comportement.
3. **La vérification GitHub bloquait la boucle GTK** : `urlopen` synchrone avec un délai de 8 s plus le DNS, donc l'interface pouvait geler. Elle tourne maintenant dans un thread, et la réponse revient par `GLib.idle_add`.
4. **GPU affiché « Source : LibreHardwareMonitor » sous Linux** : le backend n'envoyait pas `source`. Chaque carte porte maintenant `nvml` ou `drm`, et l'UI affiche « NVML » ou « DRM / hwmon ». Un test couvre ce point.
5. **Libellés trompeurs** : la file du planificateur s'affichait sous « Appels système/s » et les slab sous « Pool paginé / non paginé ». Les libellés sont maintenant « En exécution » et « Slab », comme l'annonce le README.
6. **Textes Windows visibles sous Linux** :
   - « IPv6 : non supporté par Windows » sur chaque connexion IPv6 ;
   - messages GPU qui citaient LibreHardwareMonitor et les « moteurs Windows » ;
   - « Hyper-V » ;
   - « 0 paquets analysés » ;
   - textes de secours de `index.html` (« résolveur Windows », « préférence partagée avec les autres apps »).
7. **URL À propos** : `index.html` contenait en dur `Dashboard-Releases` (le dépôt Windows). Elle pointe maintenant vers `Dashboard-Linux-Releases`.
8. **README** :
   - la commande d'installation pointait vers les releases du dépôt *source*, alors que le canal officiel est `Dashboard-Linux-Releases` (CGU, mentions, app) ;
   - la justification de `--share=network` oubliait la vérification GitHub.
9. **metainfo** : ajout de `url type="homepage"`. `appstreamcli validate` passe maintenant.
10. **Tests** : 27 → 51 (`tests/test_sensors.py`) :
    - hwmon et batterie sur un faux sysfs ;
    - lecture de vrais fichiers `/proc` ;
    - netlink `sock_diag` avec des messages synthétiques (IPv4 mappé, compteurs `tcp_info`) et avec un vrai socket LISTEN ;
    - filtrage et débits de `connmon` (loopback/LISTEN masqués, liste noire, réseau local) ;
    - agent RPC face à des lignes hostiles ;
    - contrat du pont : chaque méthode appelée par l'UI est exposée, chaque méthode locale a son handler ;
    - documents légaux protégés contre la traversée de chemin ;
    - source GPU ;
    - vérification GitHub en opt-in.

    `ui_probe.py` couvre aussi l'onglet Batterie, À propos, les documents légaux et la langue.

## 2bis. Licence et fichiers légaux alignés sur le Dashboard Windows

- `LICENSE` : texte complet de la GPL v3, identique octet pour octet à celui du dépôt `Dashboard` (sha256 `3972dc97…`).
- Nouveaux fichiers, adaptés de la référence `Mr-Aurevo-X/Dashboard` à Linux, Flatpak et XDG :
  - `NOTICE`, `PRIVACY.md`, `SECURITY.md`, `TERMS.md`, `THIRD_PARTY_NOTICES.md`, `TRADEMARK.md` ;
  - `LICENSE.fr.md`, un résumé non officiel sur le modèle de Hub-Systeme.
- `THIRD_PARTY_NOTICES.md` couvre GeoLite2 (MaxMind, EULA), les polices OFL et le runtime GNOME (Python, PyGObject, GTK, WebKitGTK).
- `ui/legal/*.{fr,en}.md`, les documents affichés dans À propos (CGU, confidentialité, mentions, licences), sont réécrits en GPL. La vérification des mises à jour y est décrite comme opt-in, et les chemins de données comme XDG/Flatpak.
- En-têtes SPDX passés à `GPL-3.0-or-later` dans tous les fichiers source (py, js, css, html). L'en-tête manquant de `ui/support-crypto.css` a été ajouté.
- metainfo : `project_license` vaut maintenant `GPL-3.0-or-later`.
- Ajout de `ui/fonts/OFL.txt` : la licence OFL des polices manquait, alors qu'elle doit accompagner les fichiers.
- Le Flatpak installe `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md` et `TRADEMARK.md` dans `/app/share/licenses/io.github.mraurevox.Dashboard/`.
- README entièrement en anglais, sur la structure du README Windows : accroche, badges, Features, installation Flatpak uniquement, Privacy, Build, License.
- Test `LicenseConsistencyTests` : une seule licence dans LICENSE, le metainfo, les en-têtes et les documents ; les licences sont livrées dans le Flatpak.

## 3. Manifest Flatpak : permissions

| Accès | Justification | Verdict |
| --- | --- | --- |
| `--talk-name=org.freedesktop.Flatpak` | Lance l'agent sur l'hôte (`flatpak-spawn --host`). Dans le bac à sable, l'espace de PID isolé ne montre que l'app. **Le bac à sable ne protège donc plus l'hôte.** | Nécessaire pour un moniteur complet. Documenté. Cette permission empêche à elle seule Flathub. |
| `--share=network` | Vérification GitHub opt-in (faite par la fenêtre) et DNS inverse de l'agent de secours. | Justifié. L'UI a une CSP `connect-src 'none'`. |
| `--system-talk-name=org.freedesktop.UDisks2` | SMART, seulement en mode secours (pas de `python3` ≥ 3.10 sur l'hôte). | Justifié. |
| `--device=dri`, `wayland`, `fallback-x11`, `ipc` | Rendu WebKitGTK. | Minimal. |
| `/sys`, `/proc` | **Aucun `--filesystem`** : l'agent hôte lit `/proc` et `/sys` sur l'hôte. L'agent de secours n'a que le `/sys` par défaut du bac à sable et son propre `/proc`. | OK |

App-id `io.github.mraurevox.Dashboard` : cohérent avec le manifest, le `.desktop`, le metainfo, les icônes et `paths.APP_ID`.

## 4. Sécurité

- **Secrets** : gitleaks sur tout l'historique (7 commits) n'a rien trouvé. Le dépôt ne contient ni `.env`, ni clé, ni jeton.
- **Serveur local** : **il n'y en a pas.** L'UI est chargée en `file://`, et le pont passe par `WebKit.UserContentManager` (`messageHandlers`). Aucun port n'est ouvert : rien n'écoute, ni sur 127.0.0.1 ni ailleurs.
- **Navigation** : `decide-policy` n'autorise que `ui/`. Les liens `https://` partent vers le navigateur système. Les autres schémas sont ignorés.
- **CSP** stricte : `default-src 'none'`, `connect-src 'none'`, pas de `unsafe-eval`.
- **Agent hôte** :
  - il n'accepte que les méthodes en liste blanche (`Api.METHODS`), avec des arguments typés ;
  - `kill_process` envoie seulement SIGTERM, via `pidfd` (pas de course sur la réutilisation de PID) ; il vérifie le nom et refuse les processus système, les ancêtres de l'agent et les processus de root ou d'autres utilisateurs (pas de droits) ;
  - `open_drive` n'accepte que des points de montage connus et appelle `xdg-open` avec une liste d'arguments.
- **Injections shell** : aucun `shell=True` ni `os.system`. Tous les `subprocess` (`busctl`, `iw`, `xdg-open`, `flatpak-spawn`) reçoivent des listes d'arguments.
- **Élévation de privilèges** : aucune (pas de `sudo`, `pkexec` ni setuid). « Couper une connexion » reste désactivé, car il faudrait root.
- **XSS** : sondage des `innerHTML` de l'UI. Les données externes (noms de processus, PTR du DNS inverse, ASN, modèles) passent par `esc()`. Les noms d'hôte PTR sont contrôlés par des tiers : c'est l'entrée la plus sensible, et elle est échappée.
- **Appels réseau** : il y en a deux, tous deux annoncés.
  - La vérification GitHub (opt-in à présent).
  - Le **DNS inverse de l'onglet Connexions, coché par défaut** (`#cxRdns`). Il envoie les IP distantes au résolveur du système. C'est annoncé (confidentialité, À propos), mais ce n'est pas strictement « 100 % local » → **décision produit à prendre** (voir section 6).
  - Aucune télémétrie.

## 5. Cohérence

- **Version** : 0.8.0 partout (`VERSION`, `__init__`, metainfo, README). Le manifest ne porte pas de version (normal).
- **Licence** : passage de PolyForm Noncommercial 1.0.0 à **GPL-3.0-or-later**, sur consigne de l'utilisateur, comme le Dashboard Windows (voir section 2bis). Les releases 0.7.0 et antérieures restent sous PolyForm ; c'est écrit dans NOTICE, TERMS, LICENSE.fr.md et le README.
- **Dépôt `Dashboard-Linux-Releases`** (lu sans rien modifier) : **aucune release**, seulement un README. La vérification de mise à jour ne trouvera donc rien tant qu'aucune release n'y est publiée.
- **Chemins de release** : tous sont Flatpak, aucun chemin non-Flatpak. Le seul script de release est `build-flatpak.sh` ; `Lancer.sh` sert uniquement au développement.
  - Mais **la release v0.7.0 est publiée dans le dépôt source `Dashboard-Linux`** (asset `Dashboard.flatpak`, marquée Latest), et non dans `Dashboard-Linux-Releases`. Son texte donne l'ancienne URL d'installation. → À ranger (voir section 6). Je ne l'ai pas modifiée.
- CGU, confidentialité, mentions et notices sont présentes en FR et EN, et le Flatpak les sert (test).

## 5bis. Réglages GitHub (lus, **rien modifié**)

- Visibilité : **PRIVÉ**.
- Description en français : « … Flatpak, 100 % local ». Celle du Dashboard Windows est en anglais.
- Pas de topics, pas d'homepage. Le Dashboard Windows a des topics et `https://mr-aurevo-x.github.io`.
- Licence détectée : « Other » ; elle passera à GPL-3.0 une fois le nouveau `LICENSE` sur `master`.
- Branche par défaut : `master` (pas `main`).
- **Signalement privé de vulnérabilités indisponible** : l'API répond 404, car la fonction n'existe que sur un dépôt public. Pourtant `SECURITY.md` y renvoie, comme sur Windows. C'est cohérent seulement une fois le dépôt public.
- À faire par l'utilisateur, s'il le souhaite :
  - passer la description en anglais (par exemple « Local system dashboard for Linux (Flatpak): CPU, GPU, RAM, fans, storage, battery, network and live connections. No telemetry. ») ;
  - ajouter des topics (`dashboard`, `system-monitor`, `hardware-monitor`, `linux`, `flatpak`, `gtk4`, `webkitgtk`, `python`) et la homepage ;
  - activer le signalement privé quand le dépôt sera public.

## 6. Reste à faire ou à décider (non corrigé)

- **A. GPL et dépôt source privé : bloquant avant de publier un binaire GPL.** La GPL v3 (section 6) impose de fournir le code source correspondant à ceux qui reçoivent le Flatpak. Tant que `Dashboard-Linux` reste privé, chaque release dans `Dashboard-Linux-Releases` doit être accompagnée de son source (par exemple une archive `Dashboard-Linux-<version>-source.tar.gz` attachée à la release, ou une offre écrite), à moins que le dépôt source ne devienne public. C'est une décision de l'utilisateur.
- **B. Droit applicable** : le Dashboard Windows est incohérent. `TERMS.md` à la racine dit « Belgian law », tandis que `ui/legal/terms.*.md` dit « droit français ». Ici, j'ai repris le fichier racine (droit belge) partout. À confirmer, puis à corriger côté Windows.
- **C. GeoLite2 et DB-IP** : le Dashboard Windows est passé à DB-IP Lite (CC BY 4.0, sans contrainte de mise à jour à 30 jours). Ici, les bases GeoLite2 datent du 17/18 juillet 2026, soit environ 5 mois, ce qui dépasse le délai de 30 jours de l'EULA MaxMind. Passer à DB-IP Lite alignerait les deux apps : il faudrait télécharger les bases, adapter `mmdb.Geo` (noms de fichiers et champs) et mettre à jour les notices.

1. **DNS inverse coché par défaut** (onglet Connexions) : faut-il le passer en opt-in comme la vérification GitHub ? C'est une décision produit.
2. **Release v0.7.0 dans le dépôt source** : faut-il la déplacer ou la supprimer, et publier 0.8.0 (GNOME 51) dans `Dashboard-Linux-Releases` ? Une publication est hors du périmètre de cet audit.
3. **Installation par URL** : le README indique maintenant de télécharger `Dashboard.flatpak`, puis `flatpak install --user Dashboard.flatpak`, la forme vérifiée. L'ancienne forme `flatpak install --user https://…/Dashboard.flatpak` : la page de manuel de Flatpak ne dit pas clairement si un bundle peut s'installer depuis une URL. Il faut le vérifier quand une release existera. Sinon, documenter `curl -LO` puis `flatpak install --user Dashboard.flatpak`, ou publier un `.flatpakref`/dépôt OSTree.
4. **Données GeoLite2 commitées** (`data/geo/*.mmdb`, redistribuées dans le Flatpak). L'EULA MaxMind impose de les mettre à jour (ou de les supprimer) sous 30 jours après une nouvelle version, et l'attribution est présente. Il faut un processus de mise à jour, ou une vérification juridique de la redistribution.
5. **Mode secours dans le bac à sable** (hôte sans `python3` ≥ 3.10) : non testé ici, car l'hôte a Python 3.14. Il faudrait le tester, ainsi que la présence de `busctl` dans le runtime GNOME pour SMART.
6. **`Lancer.sh` (repli Flatpak de dev)** : il donne `--socket=session-bus` et `--filesystem=host:ro`. C'est large, mais réservé au développement ; à garder en tête.
7. **Puissance CPU (RAPL)** affichée « — » sans root, et **coupure de connexion** désactivée : ce sont des limites connues, documentées dans le README.
8. **Capteurs NCT6687D** : certaines sondes génériques remontent 83 à 90 °C (Thermistor 0/1/15). Seuls quelques libellés sont marqués « non fiable ». La liste `_UNRELIABLE_TEMPS` mériterait d'être revue sur plus de cartes MSI.
9. **Sonde UI** : au démarrage, l'onglet mémorisé peut remplacer le premier clic de la sonde (artefact du test, pas de l'app).
10. **Flathub** : hors de portée tant que la licence est non libre et que `org.freedesktop.Flatpak` est requis. C'est assumé dans le README.

## 7. Publication (2026-12-13)

Feu vert de l'utilisateur (`PUBLICATION.md`) : un seul dépôt pour le code et les releases. Le contrôle de mise à jour, l'URL « À propos », la metainfo, le README et les documents légaux visent désormais `Mr-Aurevo-X/Dashboard-Linux` ; les mentions de `Dashboard-Linux-Releases` plus haut décrivent l'état avant publication. Version 0.8.1, `CHANGELOG.md` ajouté. Scan de secrets (gitleaks sur tout l'historique + grep) : rien. `Dashboard-Linux-Releases` (privé, un README, 0 release) devient inutile : signalé, non supprimé. La release v0.7.0 reste dans `Dashboard-Linux`, ce qui est maintenant le bon dépôt.

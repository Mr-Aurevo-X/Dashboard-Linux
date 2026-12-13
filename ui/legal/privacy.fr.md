Politique de confidentialité — Dashboard
Éditeur : Mr-Aurevo-X · Produit : Dashboard (Linux)
Copyright (C) 2026 Mr-Aurevo-X

1. Collecte par l’éditeur : aucune
Mr-Aurevo-X n’a aucun serveur pour Dashboard et ne collecte aucune donnée personnelle. Pas de compte, pas d’analytique, pas de rapport de plantage, pas d’envoi d’usage. Les droits qui supposent un fichier chez l’éditeur ne s’appliquent pas : il n’y en a pas.

2. Ce qui reste sur l’ordinateur
Tout s’exécute en local (Python, GTK 4, WebKitGTK). Les compteurs, les capteurs, les compteurs d’octets par socket lus dans le noyau (sans capture de paquets) et les recherches DB-IP Lite (pays, ASN) ne quittent jamais l’ordinateur. L’onglet Connexions ne lit les tables de sockets que pendant qu’il est ouvert, et rien n’en est enregistré.

Enregistré sur le disque, dans le dossier de données de Dashboard : ~/.var/app/io.github.mraurevox.Dashboard/data/dashboard sous Flatpak, ~/.local/share/dashboard lancé depuis les sources.
- settings.json : langue, case de vérification des mises à jour et option noms d’hôtes. Il n’appartient qu’à Dashboard.
- blacklist.txt : la liste noire d’IP importée, s’il y en a une.
- webkit/ : fichiers de travail du moteur de la fenêtre et réglages d’affichage (onglet, seuil, noms de ventilateurs, mode PRIVÉ).
Pour tout effacer : flatpak uninstall --delete-data io.github.mraurevox.Dashboard, ou supprimer ce dossier.

3. Connexions réseau
- « Vérifier les mises à jour » (décochée par défaut) : si vous la cochez, une requête HTTPS vers api.github.com au démarrage pour la dernière release de https://github.com/Mr-Aurevo-X/Dashboard-Linux. GitHub (Microsoft) reçoit votre adresse IP et le nom de l’app. Rien n’est téléchargé. Décochée : aucune requête.
- Onglet Connexions, option « Noms d’hôtes (DNS inverse) » (désactivée par défaut) : si vous l’activez, Dashboard cherche le nom de chaque IP distante via le résolveur DNS du système, et envoie donc les adresses IP de vos connexions à votre serveur DNS (votre FAI, votre box ou le résolveur que vous avez configuré). Désactivée : aucune recherche DNS inverse. Les réglages d’avant la version 0.8.2 où vous n’aviez jamais touché à cette option passent à désactivée.
- Au clic seulement : la page de release (github.com) et Discord (discord.com) s’ouvrent dans votre navigateur. Les dons crypto copient seulement une adresse dans le presse-papiers.
- Les bases DB-IP Lite (pays, ASN) sont livrées avec l’application ; elles sont téléchargées à la construction du Flatpak, pas à l’exécution. Dashboard ne contacte jamais DB-IP.

4. Contact
GitHub : https://github.com/Mr-Aurevo-X/Dashboard-Linux (issues)
Discord (facultatif) : https://discord.com/users/406891052516114442

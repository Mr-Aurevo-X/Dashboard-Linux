# Conditions d’utilisation — Dashboard Linux

Éditeur : Mr-Aurevo-X
Produit : Dashboard (Linux, Flatpak `io.github.mraurevox.Dashboard`)
Copyright (C) 2026 Mr-Aurevo-X

## 1. Licence

Dashboard est un logiciel libre sous licence GNU General Public License v3.0 ou ultérieure (`LICENSE`). Vous pouvez l’utiliser, l’étudier, le modifier et le partager selon cette licence. Ces conditions décrivent le fonctionnement des versions officielles ; elles n’ajoutent aucune restriction à la GPL.

Versions officielles : le paquet Flatpak `Dashboard.flatpak` sur https://github.com/Mr-Aurevo-X/Dashboard-Linux/releases. Les versions Linux sont uniquement en Flatpak. Code source : https://github.com/Mr-Aurevo-X/Dashboard-Linux.

Les versions publiées avant ce changement (0.7.0 et antérieures) restent sous la licence PolyForm Noncommercial 1.0.0 avec laquelle elles ont été diffusées.

## 2. Aucune garantie

LE LOGICIEL EST FOURNI EN L’ÉTAT, SANS GARANTIE D’AUCUNE SORTE (articles 15 et 16 de la GPL).

Dashboard lit les capteurs matériels dans le noyau Linux (`/proc`, sysfs : hwmon, DRM, power_supply), via NVML pour les cartes NVIDIA et via UDisks2 pour le SMART. Températures, ventilateurs, tensions et compteurs dépendent de votre matériel et de ses pilotes : ils peuvent manquer ou être faux. Une sonde absente est une mesure qui manque, pas une valeur promise. Vous lancez le programme à vos risques. Dashboard n’écrit jamais dans les capteurs : il ne modifie ni la vitesse des ventilateurs, ni les fréquences, ni les tensions.

## 3. Aucune mise à jour garantie

L’éditeur n’a aucune obligation de fournir des versions futures, des correctifs ou une maintenance. Dashboard ne télécharge et n’installe jamais rien de lui-même. Si vous activez l’option (elle est désactivée par défaut), il signale au démarrage qu’une release GitHub plus récente existe, avec un lien vers sa page. Vous installez la nouvelle version vous-même.

## 4. Actions locales

Terminer un processus demande un second clic et lui envoie SIGTERM. Cela ne marche que sur vos propres processus ; les processus système et Dashboard lui-même sont refusés. Couper une connexion demande root sous Linux : ce bouton reste désactivé. Ces actions restent sur cet ordinateur.

Pour voir tous les processus, le Flatpak lance son agent de capteurs sur l’hôte (`flatpak-spawn --host`, permission `org.freedesktop.Flatpak`). Le bac à sable Flatpak n’isole donc pas Dashboard de votre système. C’est le même choix que les autres moniteurs système complets.

## 5. Soutien facultatif

Discord et les dons crypto sont volontaires. Un don n’est pas un prix de licence : il n’achète ni support, ni mise à jour, ni droit. Une transaction crypto est irréversible : aucun remboursement. Vérifiez l’adresse et le réseau avant d’envoyer.

## 6. Contributions

Les issues (bugs, idées) sont bienvenues sur GitHub. Les pull requests ne sont pas acceptées. Failles de sécurité : signalement privé, voir `SECURITY.md`.

## 7. Droit applicable

Droit belge, sous réserve des règles impératives de protection des consommateurs du pays de l'utilisateur. Rien dans ces conditions ne limite les droits que vous donne la GPL.

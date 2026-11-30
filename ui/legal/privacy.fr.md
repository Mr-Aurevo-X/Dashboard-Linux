# Confidentialité — Dashboard

Dashboard ne crée pas de compte et n’envoie pas de télémétrie à Mr-Aurevo-X.

Les mesures restent sur la machine (fichiers /proc, sysfs, NVML pour NVIDIA, DRM pour AMD et Intel). Les bases GeoLite2 sont lues en local. Le DNS inverse, s’il est activé, interroge le résolveur du système pour les adresses affichées dans Connexions.

Le seul appel vers GitHub est la lecture de la dernière release, et seulement si la case est cochée. Le dépôt visé est Mr-Aurevo-X/Dashboard-Linux-Releases. Rien n’est téléchargé.

Les préférences (langue, case de mise à jour) et la liste noire sont dans le dossier de données de Dashboard sur cette machine. Sous Flatpak, ce dossier fait partie des données de l’application.

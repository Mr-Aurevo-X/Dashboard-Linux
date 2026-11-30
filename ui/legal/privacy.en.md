# Privacy — Dashboard

Dashboard creates no account and sends no telemetry to Mr-Aurevo-X.

Readings stay on the machine (/proc, sysfs, NVML for NVIDIA, DRM for AMD and Intel). GeoLite2 databases are read locally. Reverse DNS, when enabled, asks the system resolver for addresses shown in Connections.

The only call to GitHub is reading the latest release, and only if the checkbox is on. The repository is Mr-Aurevo-X/Dashboard-Linux-Releases. Nothing is downloaded.

Preferences (language, update checkbox) and the blocklist live in Dashboard’s data folder on this machine. Under Flatpak that folder is part of the application data.

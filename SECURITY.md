# Security policy — Dashboard Linux

## Supported versions

Only the latest release on https://github.com/Mr-Aurevo-X/Dashboard-Linux-Releases/releases
gets security fixes. Older versions and modified builds are not covered.

## Reporting a vulnerability

Please report privately through GitHub: **Security › Report a vulnerability**
on https://github.com/Mr-Aurevo-X/Dashboard-Linux (private vulnerability
reporting). Do not post exploit details in a public issue. You will get an
answer on a best-effort basis: this is a one-person project, without a bug
bounty.

## Scope

Dashboard runs as your user, never as root, and needs no elevation. Its
Flatpak holds `--talk-name=org.freedesktop.Flatpak` so that its sensor agent
can run on the host (`flatpak-spawn --host`): **the sandbox does not isolate
Dashboard from your session.** In scope:

- anything that lets a web page, a file or another program make Dashboard run
  code, read or write files, signal processes or start programs on the host;
- the WebKit bridge (`src/dashboard/shell.py`: `window.pywebview.api`, the
  navigation policy) and the local UI (`ui/`): script injection, navigation
  outside the bundled UI;
- the host agent's RPC (`src/dashboard/agent.py`, method allow-list in
  `src/dashboard/api.py`), `kill_process` and `open_drive`;
- the parsers of untrusted data: GeoLite2 `.mmdb` files, the imported
  blocklist, reverse DNS names, netlink replies, `/proc` and sysfs text;
- the optional update check (`src/dashboard/release_notice.py`).

Out of scope: vulnerabilities of WebKitGTK, GTK, the GNOME runtime, Flatpak,
the kernel or the NVIDIA driver themselves (report them upstream), a session
that is already compromised, and the documented consequence of
`org.freedesktop.Flatpak` above.

## Design notes

- No server, no account, no telemetry, and no listening socket: the UI is
  loaded from `file://` and talks to Python through WebKit message handlers.
  The only automatic network request is the update check to `api.github.com`,
  off by default (see PRIVACY.md). The UI's Content-Security-Policy has
  `connect-src 'none'`.
- Navigation is limited to the bundled `ui/` folder; `https://` links open in
  the system browser, other schemes are dropped.
- The host agent accepts only allow-listed method names with typed arguments.
  `kill_process` sends SIGTERM through a pidfd (no PID-reuse race), only if the
  name still matches, and refuses system processes and Dashboard's own
  ancestors. `open_drive` only opens known mount points with `xdg-open`.
- No `shell=True`, no `sudo` or `pkexec`: every subprocess gets an argument list.
- Untrusted text shown in the UI (process names, reverse DNS names, ASN
  names, device models) is HTML-escaped.

# PROJECT.md — calender.narendrashete.com

## Status
- Repo pushed: github.com/narendrashete/calender (public).
- LIVE since 2026-12-04: https://calender.narendrashete.com (prime-dev, Caddy, auto https). DNS A record `calender` → prime-dev IP in GoDaddy.
- Visitor stats: built 2026-12-05 (`analytics/`); live once setup.sh is re-run on prime-dev.
- Preview copy also published as a claude.ai artifact (owner-only).

## Known limitations
- Data hand-transcribed from photos; expect a few small corrections.
- 2027 only; no sunrise/sunset or moon-rashi data.

## Change log
- **2026-12-04** — Built from 12 photos of a printed 2027 Marathi calendar: all days' tithi,
  events, शुभ दिवस, moon/ekadashi/sankashti markers. Month/week views, date zoom card,
  search, hash links. Removed the page-flip month animation at owner's request (flicker).
  Added Prime Computers credit. Repo + deploy scripts created.
- **2026-12-04** — Deploy switched from nginx/certbot to Caddy: prime-dev has no nginx (first
  setup.sh run failed at the nginx copy step after cloning).
- **2026-12-05** — Visitor stats: the page logs anonymous events (opens, months, dates opened,
  searches incl. ones with no result, week view, time on page, device, referrer) to a small
  stdlib Python + SQLite service; private no-login stats page at `/stats/<code>` (code only in
  the server's /etc/calender-stats.env) for checking from a phone. setup.sh now installs the
  `calender-stats` systemd service and routes `/hit` + `/stats/*` through Caddy.
- **2026-12-06** — Installable offline app (PWA): manifest, "न" calendar icons, service worker
  that keeps every file on the device, fonts self-hosted (no Google Fonts call), install button
  (Android prompt / iPhone Add-to-Home-Screen steps). Stats page shows app opens vs browser
  and installs. Deploy with update.sh (no Caddy change needed).

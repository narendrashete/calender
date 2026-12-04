# PROJECT.md — calender.narendrashete.com

## Status
- Repo pushed: github.com/narendrashete/calender (public).
- DNS A record `calender` → prime-dev IP added in GoDaddy 2026-12-04.
- Deploying: re-run `deploy/setup.sh` (now Caddy) in the hPanel terminal, then verify https.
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

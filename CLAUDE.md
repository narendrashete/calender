# CLAUDE.md — calender.narendrashete.com (दिनदर्शिका २०२७)

General workspace rules live in `D:\Claude_workspace\CLAUDE.md`. Live state and change log
are in `PROJECT.md` — keep both in sync when you finish a session.

## What this is
A Marathi wall-calendar for 2027 as ONE self-contained static page. No backend, no API,
no build tooling beyond `build.py`. Public repo `narendrashete/calender` (spelling "calender"
is intentional — matches the domain).

## Files
```
src/app.html   page: CSS + markup + JS. Has the placeholder /*DATA*/ where data is inlined.
src/data.js    HEAD[] (Hindu month/शके line per month) + RAW[] (one template string per month).
build.py       inlines data.js into app.html → index.html
index.html     BUILD OUTPUT, committed (the server serves it as-is). Never edit by hand.
deploy/        setup.sh (one-time VPS setup: clone + Caddy site block), update.sh (git pull)
```
Always edit `src/`, run `python build.py`, commit both `src/` and `index.html`.

## Data format (src/data.js → RAW)
One line per day: `day|tithi|flags(shubh note)|event;event;...`
Flags: `s` शुभ दिवस, `e` एकादशी, `a` अमावास्या, `p` पौर्णिमा, `k` संकष्टी, `h` holiday (red
numeral; Sundays are red automatically), `f` major festival (first event shown in red, listed
under "प्रमुख सण"). Text in parentheses after flags = शुभ दिवस timing, e.g. `s(दु.२.५५ प.)`.
For `f` days put the main festival FIRST in the event list.
Data was hand-transcribed from photos of a printed 2027 Marathi calendar (Dec 2026); a few
small-print names/tithis may be wrong — fix them in place when the owner reports them.
Not included: sunrise/sunset, moon rashi.

## Page behaviour (src/app.html)
- Month chips + ‹ › + ←/→ keys + swipe change month. Month changes are INSTANT — the owner
  asked to remove the page-flip animation (it flickered). `flip()` is left unused; don't
  re-wire it unless asked.
- Tap a date → zoom card (animates from the cell) with full details, prev/next day.
- Views: संपूर्ण महिना (6-row grid, always 42 cells) / आठवडा (7 full-detail rows).
- Festival search box; hash links `#oct`, `#oct-9`, `#oct-week`.
- Theme follows prefers-color-scheme. Fonts: Mukta + Rozha One from Google Fonts.
- Branding: "Developed by Prime Computers" clickable logo (base64 PNG inlined, same asset as
  Aarti Sangrah/PrimeGem) in the bottom section, linking to https://www.primecomputers.co.in.
- No "सायकेत डिजिटल" branding or Kalnirnay watermark anywhere — owner asked to remove it.

## Deployment
Target: https://calender.narendrashete.com on the prime-dev VPS (Hostinger, Ubuntu + Caddy — no nginx; Caddy does https itself,
access via hPanel → VPS → Terminal, not SSH). Static files served from `/var/www/calender`.
- One-time: DNS A record `calender` → prime-dev IP, then as root:
  `curl -fsSL https://raw.githubusercontent.com/narendrashete/calender/main/deploy/setup.sh | bash`
- Updates: push to main, then on the VPS `/var/www/calender/deploy/update.sh` (no restart).

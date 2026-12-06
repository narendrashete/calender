# दिनदर्शिका २०२७ — Marathi Calendar 2027

Interactive Marathi calendar (दिनदर्शिका) for 2027: tithi, festivals, jayanti/punyatithi,
शुभ दिवस times, पौर्णिमा / अमावास्या / एकादशी / संकष्टी — all 12 months.

Live: **https://calender.narendrashete.com**

- Pick any month from the top bar, or use ← → / swipe
- Tap a date to zoom in on its full details
- Switch between full-month and week view
- Search festivals (e.g. दसरा)
- Deep links: `#oct`, `#oct-9`, `#oct-week`
- Install it as an app (button at the top) — works without internet after the first visit

One `index.html` plus a service worker, manifest, icons and self-hosted fonts — `python build.py` builds `index.html` and `sw.js` from `src/`.
Anonymous visitor counts (no cookies) go to a small stats service in `analytics/`; the owner's
stats page has a private link that is kept on the server, not in this repo.

Developed by [Prime Computers](https://www.primecomputers.co.in).

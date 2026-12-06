#!/usr/bin/env python3
"""Visitor log + private stats page for calender.narendrashete.com.

Python standard library only (3.8+). Runs on 127.0.0.1 behind Caddy as the
`calender-stats` systemd service (see deploy/setup.sh).

  POST /hit            one anonymous event from the calendar page (sendBeacon JSON)
  GET  /stats/<code>   the stats page; <code> lives only in the server's
                       /etc/calender-stats.env (CALSTATS_CODE) — never in this public repo.

What is stored: a random visitor id and visit id made by the browser (no cookies,
no IP address, no name), the event, the page/date/search text, device type,
OS, browser, screen width and the referring site's host name.
"""
import hmac
import html
import json
import os
import re
import sqlite3
import sys
import threading
import time
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

DB_PATH = os.environ.get("CALSTATS_DB", "/var/lib/calender-stats/stats.db")
CODE = os.environ.get("CALSTATS_CODE", "")
HOST = os.environ.get("CALSTATS_HOST", "127.0.0.1")
PORT = int(os.environ.get("CALSTATS_PORT", "8737"))
SITE = os.environ.get("CALSTATS_SITE", "calender.narendrashete.com")
IST = timezone(timedelta(hours=5, minutes=30))  # India has no daylight saving

EVENTS = {"open", "month", "date", "search", "view", "bye", "install"}
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MONTH_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_MR = ["जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट",
            "सप्टेंबर", "ऑक्टोबर", "नोव्हेंबर", "डिसेंबर"]
SRC_NAME = {"grid": "Tapped a date in month view", "week": "Tapped a day in week view",
            "list": "Festival list below the calendar", "search": "Search result",
            "arrow": "Next / previous day in the card", "link": "Shared link (#oct-9)"}
BOT_RE = re.compile(r"bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit|python|curl|wget", re.I)
ID_RE = re.compile(r"^[a-z0-9]{6,24}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS hits(
  id INTEGER PRIMARY KEY,
  ts INTEGER NOT NULL,          -- unix seconds
  day TEXT NOT NULL,            -- YYYY-MM-DD in India time
  vid TEXT NOT NULL,            -- random id kept in the browser (localStorage)
  sid TEXT NOT NULL,            -- random id per visit (30 min idle = new visit)
  ev TEXT NOT NULL,             -- open | month | date | search | view | bye | install
  page TEXT, lbl TEXT, q TEXT, n INTEGER, src TEXT,
  ref TEXT, dev TEXT, os TEXT, br TEXT, w INTEGER, dur INTEGER);
CREATE INDEX IF NOT EXISTS hits_day ON hits(day);
CREATE INDEX IF NOT EXISTS hits_ts ON hits(ts);
"""


# ---------------------------------------------------------------- storage

class Store:
    def __init__(self, path):
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()

    def add(self, row):
        with self.lock:
            self.db.execute(
                "INSERT INTO hits(ts,day,vid,sid,ev,page,lbl,q,n,src,ref,dev,os,br,w,dur)"
                " VALUES(:ts,:day,:vid,:sid,:ev,:page,:lbl,:q,:n,:src,:ref,:dev,:os,:br,:w,:dur)", row)
            self.db.commit()

    def q(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0][0] if r and r[0][0] is not None else 0


# ---------------------------------------------------------------- parsing

def device(ua):
    u = ua.lower()
    if "ipad" in u or ("android" in u and "mobile" not in u) or "tablet" in u:
        dev = "Tablet"
    elif "mobi" in u or "iphone" in u or "android" in u:
        dev = "Mobile"
    else:
        dev = "Desktop"
    if "android" in u:
        os_ = "Android"
    elif "iphone" in u or "ipad" in u or "ios" in u:
        os_ = "iPhone / iPad"
    elif "windows" in u:
        os_ = "Windows"
    elif "mac os" in u or "macintosh" in u:
        os_ = "Mac"
    elif "cros" in u:
        os_ = "ChromeOS"
    elif "linux" in u:
        os_ = "Linux"
    else:
        os_ = "Other"
    if "edg/" in u:
        br = "Edge"
    elif "samsungbrowser" in u:
        br = "Samsung Internet"
    elif "opr/" in u or "opera" in u:
        br = "Opera"
    elif "fban" in u or "fbav" in u or "instagram" in u:
        br = "Facebook / Instagram app"
    elif "whatsapp" in u:
        br = "WhatsApp"
    elif "firefox" in u or "fxios" in u:
        br = "Firefox"
    elif "chrome" in u or "crios" in u:
        br = "Chrome"
    elif "safari" in u:
        br = "Safari"
    else:
        br = "Other"
    return dev, os_, br


def clean(v, n):
    if v is None:
        return None
    s = re.sub(r"[\x00-\x1f\x7f]", " ", str(v)).strip()[:n]
    return s or None


def to_int(v, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return None


def parse_hit(body, ua, now=None):
    """Body JSON -> row dict, or None if it is not a valid calendar event."""
    if BOT_RE.search(ua or ""):
        return None
    try:
        d = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict):
        return None
    vid, sid, ev = str(d.get("v", "")), str(d.get("s", "")), d.get("e")
    if ev not in EVENTS or not ID_RE.match(vid) or not ID_RE.match(sid):
        return None
    now = time.time() if now is None else now
    dev, os_, br = device(ua or "")
    ref = clean(d.get("r"), 80)
    if ref:
        ref = ref.lower()
        if ref.startswith("www."):
            ref = ref[4:]
        if ref == SITE:
            ref = None
    return {
        "ts": int(now), "day": datetime.fromtimestamp(now, IST).strftime("%Y-%m-%d"),
        "vid": vid, "sid": sid, "ev": ev,
        "page": clean(d.get("p"), 24), "lbl": clean(d.get("l"), 80),
        "q": clean(d.get("q"), 60), "n": to_int(d.get("n"), 0, 9999),
        "src": clean(d.get("src"), 12), "ref": ref,
        "dev": dev, "os": os_, "br": br,
        "w": to_int(d.get("w"), 0, 10000), "dur": to_int(d.get("dur"), 0, 86400),
    }


class RateLimit:
    """At most `limit` events per IP in `window` seconds (memory only)."""

    def __init__(self, limit=300, window=600):
        self.limit, self.window, self.seen = limit, window, defaultdict(deque)
        self.lock = threading.Lock()

    def ok(self, ip, now=None):
        now = time.time() if now is None else now
        with self.lock:
            dq = self.seen[ip]
            while dq and dq[0] < now - self.window:
                dq.popleft()
            if len(dq) >= self.limit:
                return False
            dq.append(now)
            if len(self.seen) > 5000:  # forget idle IPs
                for k in [k for k, v in self.seen.items() if not v or v[-1] < now - self.window]:
                    del self.seen[k]
            return True


# ---------------------------------------------------------------- report

def fmt_dur(s):
    s = int(round(s or 0))
    if s < 60:
        return "%ds" % s
    if s < 3600:
        return "%dm %02ds" % (s // 60, s % 60)
    return "%dh %02dm" % (s // 3600, s % 3600 // 60)


def fmt_n(n):
    n = int(n or 0)
    if n < 10000:
        return "{:,}".format(n)
    if n < 1000000:
        return "%.1fK" % (n / 1000)
    return "%.1fM" % (n / 1000000)


def page_name(p):
    """'oct' -> 'Oct', 'oct-week' -> 'Oct (week)', 'oct-9' -> '9 Oct'."""
    if not p:
        return "—"
    a, _, b = p.partition("-")
    if a not in MONTHS:
        return p
    m = MONTH_EN[MONTHS.index(a)]
    if b == "week":
        return m + " (week)"
    if b.isdigit():
        return "%s %s" % (b, m)
    return m


class Report:
    def __init__(self, store, days, now=None):
        self.s = store
        self.days = days  # 1 = today, 7, 30, 0 = all time
        self.now = time.time() if now is None else now
        self.today = datetime.fromtimestamp(self.now, IST).date()
        if days:
            self.d0 = self.today - timedelta(days=days - 1)
        else:
            first = store.one("SELECT MIN(day) FROM hits")
            self.d0 = date.fromisoformat(first) if first else self.today
        self.d1 = self.today

    def rng(self, d0=None, d1=None):
        return ((d0 or self.d0).isoformat(), (d1 or self.d1).isoformat())

    W = "day>=? AND day<=?"

    def tiles(self, d0, d1):
        r = self.rng(d0, d1)
        W = self.W
        s = self.s
        return {
            "visitors": s.one("SELECT COUNT(DISTINCT vid) FROM hits WHERE " + W, r),
            "new": s.one("SELECT COUNT(*) FROM (SELECT vid, MIN(day) d FROM hits GROUP BY vid)"
                         " WHERE d>=? AND d<=?", r),
            "visits": s.one("SELECT COUNT(DISTINCT sid) FROM hits WHERE " + W, r),
            "pages": s.one("SELECT COUNT(*) FROM hits WHERE ev IN ('month','date') AND " + W, r),
            "searches": s.one("SELECT COUNT(*) FROM hits WHERE ev='search' AND " + W, r),
            "time": s.one("SELECT AVG(m) FROM (SELECT MAX(dur) m FROM hits WHERE ev='bye' AND "
                          + W + " GROUP BY sid)", r),
        }

    def previous(self):
        if not self.days:
            return None
        span = (self.d1 - self.d0).days + 1
        return self.tiles(self.d0 - timedelta(days=span), self.d0 - timedelta(days=1))

    def live(self):
        return self.s.one("SELECT COUNT(DISTINCT sid) FROM hits WHERE ts>=?", (int(self.now) - 300,))

    def series(self):
        """[(label, tooltip_label, visitors, visits)] — per hour for Today, else per day."""
        r = self.rng()
        if self.days == 1:
            start = int(datetime(self.today.year, self.today.month, self.today.day, tzinfo=IST).timestamp())
            rows = self.s.q("SELECT (ts-?)/3600 h, COUNT(DISTINCT vid), COUNT(DISTINCT sid) FROM hits"
                            " WHERE " + self.W + " GROUP BY h", (start,) + r)
            got = {int(h): (v, n) for h, v, n in rows}

            def hl(h):
                h %= 24
                return "%d%s" % ((h % 12) or 12, "am" if h < 12 else "pm")

            out = []
            for h in range(24):
                v, n = got.get(h, (0, 0))
                out.append((hl(h), "%s–%s" % (hl(h), hl(h + 1)), v, n))
            return out
        rows = self.s.q("SELECT day, COUNT(DISTINCT vid), COUNT(DISTINCT sid) FROM hits WHERE "
                        + self.W + " GROUP BY day", r)
        got = {d: (v, n) for d, v, n in rows}
        d0 = max(self.d0, self.d1 - timedelta(days=119))  # chart shows at most 120 days
        out, d = [], d0
        while d <= self.d1:
            v, n = got.get(d.isoformat(), (0, 0))
            out.append(("%d %s" % (d.day, MONTH_EN[d.month - 1]), d.strftime("%a %d %b %Y"), v, n))
            d += timedelta(days=1)
        return out

    def months(self):
        rows = self.s.q("SELECT page, COUNT(*) FROM hits WHERE ev='month' AND " + self.W
                        + " GROUP BY page", self.rng())
        cnt = defaultdict(int)
        for p, n in rows:
            m = (p or "").split("-")[0]
            if m in MONTHS:
                cnt[m] += n
        return [("%s · %s" % (MONTH_EN[i], MONTH_MR[i]), cnt[m]) for i, m in enumerate(MONTHS)]

    def dates(self, limit=15):
        rows = self.s.q("SELECT page, MAX(lbl), COUNT(*) c, COUNT(DISTINCT vid) FROM hits WHERE ev='date' AND "
                        + self.W + " GROUP BY page ORDER BY c DESC LIMIT ?", self.rng() + (limit,))
        return [(page_name(p) + (" — " + l if l else ""), c, v) for p, l, c, v in rows]

    def searches(self, limit=20):
        rows = self.s.q("SELECT q, COUNT(*) c, MAX(n), COUNT(DISTINCT vid) FROM hits WHERE ev='search' AND "
                        + self.W + " GROUP BY q ORDER BY c DESC LIMIT ?", self.rng() + (limit,))
        found = [(q, c, n) for q, c, n, v in rows if (n or 0) > 0]
        none = [(q, c, n) for q, c, n, v in rows if not n]
        return found, none

    def group(self, col, ev, limit=8, null="—"):
        rows = self.s.q("SELECT COALESCE(%s, ?), COUNT(DISTINCT vid) c FROM hits WHERE ev=? AND %s"
                        " GROUP BY 1 ORDER BY c DESC LIMIT ?" % (col, self.W), (null, ev) + self.rng() + (limit,))
        return [(a, c) for a, c in rows]

    def sources(self):
        rows = self.s.q("SELECT src, COUNT(*) c FROM hits WHERE ev='date' AND " + self.W
                        + " GROUP BY src ORDER BY c DESC", self.rng())
        return [(SRC_NAME.get(s, s or "Other"), c) for s, c in rows]

    def views(self):
        rows = dict(self.s.q("SELECT page, COUNT(*) FROM hits WHERE ev='view' AND " + self.W
                             + " GROUP BY page", self.rng()))
        return [("Switched to week view", rows.get("week", 0)),
                ("Switched back to month view", rows.get("month", 0))]

    def app(self):
        r = self.rng()
        q = "SELECT COUNT(DISTINCT vid) FROM hits WHERE ev='open' AND src%s AND " + self.W
        return [("Opened the installed app", self.s.one(q % "='app'", r)),
                ("Opened in a browser", self.s.one(q % " IS NOT 'app'", r)),
                ("Installed the app (Android / computer)", self.s.one(
                    "SELECT COUNT(DISTINCT vid) FROM hits WHERE ev='install' AND " + self.W, r))]

    def recent(self, limit=50):
        return self.s.q("SELECT ts, vid, ev, page, lbl, q, n, src, ref, dev, dur FROM hits"
                        " ORDER BY id DESC LIMIT ?", (limit,))


# ---------------------------------------------------------------- HTML

e = html.escape


def delta_html(cur, prev, label):
    if prev is None:
        return ""
    if not prev:
        return ""  # nothing to compare with yet (e.g. the first weeks after launch)
    pct = (cur - prev) * 100.0 / prev
    arrow = "▲" if pct > 0 else "▼" if pct < 0 else "="
    return '<span class="dl">%s %d%% vs %s</span>' % (arrow, abs(round(pct)), label)


def tile(label, value, sub=""):
    return '<div class="tile"><div class="tl">%s</div><div class="tv">%s</div>%s</div>' % (e(label), value, sub)


def bars(rows, empty="Nothing yet.", fmt=fmt_n, extra=None):
    """Horizontal bar list. rows = [(name, value)] or [(name, value, extra_text)]."""
    if not rows or not any(r[1] for r in rows):
        return '<p class="empty">%s</p>' % e(empty)
    top = max(r[1] for r in rows) or 1
    out = ['<ul class="hb">']
    for r in rows:
        name, v = r[0], r[1]
        more = ' <span class="mu">%s</span>' % e(extra(r)) if extra else ""
        out.append('<li><div class="hn"><span>%s</span><b>%s</b>%s</div><div class="tr"><i style="width:%.1f%%"></i></div></li>'
                   % (e(str(name)), fmt(v), more, max(v * 100.0 / top, 0.8 if v else 0)))
    out.append("</ul>")
    return "".join(out)


def column_chart(series):
    """Visitors per day/hour: one series, SVG columns, tap/hover tooltip, table view."""
    n = len(series)
    W, H, top, bot, left = 480, 190, 14, 24, 30
    ph = H - top - bot
    mx = max([s[2] for s in series] + [1])
    # a round axis maximum
    step = 1
    for st in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000):
        if mx / st <= 4:
            step = st
            break
    else:
        step = 10 ** len(str(mx))
    ymax = step * max(1, -(-mx // step))
    pw = W - left - 4
    slot = pw / n
    gap = 2 if slot > 6 else 1
    bw = max(slot - gap, 1)
    g = []
    for k in range(0, ymax + 1, step):
        y = top + ph - ph * k / ymax
        g.append('<line class="gl" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/><text class="ax" x="%d" y="%.1f" text-anchor="end">%s</text>'
                 % (left, W - 4, y, y, left - 6, y + 4, fmt_n(k)))
    marks, hits = [], []
    for i, (lab, tip, v, visits) in enumerate(series):
        x = left + i * slot + gap / 2
        h = ph * v / ymax
        if v:
            r = min(4, bw / 2, h)
            y = top + ph - h
            # rounded top, square at the baseline
            marks.append('<path class="bar" d="M%.1f %.1fV%.1fq0 -%.1f %.1f -%.1fh%.1fq%.1f 0 %.1f %.1fV%.1fZ"/>'
                         % (x, top + ph, y + r, r, r, r, bw - 2 * r, r, r, r, top + ph))
        tiptext = "%s · %s visitor%s · %s visit%s" % (tip, v, "" if v == 1 else "s", visits, "" if visits == 1 else "s")
        hits.append('<rect class="hit" x="%.1f" y="%d" width="%.1f" height="%.1f" data-tip="%s"/>'
                    % (left + i * slot, top, slot, ph, e(tiptext)))
    # x labels: first, middle, last (and every 3 hours for Today)
    idx = sorted(set([0, n // 2, n - 1] + (list(range(0, 24, 3)) if n == 24 else [])))
    xl = []
    for i in idx:
        x = left + i * slot + slot / 2
        anchor = "start" if i == 0 and n > 1 else "end" if i == n - 1 and n > 1 else "middle"
        if anchor == "start":
            x = left + i * slot
        elif anchor == "end":
            x = left + (i + 1) * slot
        xl.append('<text class="ax" x="%.1f" y="%d" text-anchor="%s">%s</text>' % (x, H - 6, anchor, e(series[i][0])))
    base = '<line class="bl" x1="%d" x2="%d" y1="%d" y2="%d"/>' % (left, W - 4, top + ph, top + ph)
    svg = ('<svg viewBox="0 0 %d %d" role="img" aria-label="Visitors over time">%s%s%s%s%s</svg>'
           % (W, H, "".join(g), "".join(marks), base, "".join(xl), "".join(hits)))
    rows = "".join("<tr><td>%s</td><td>%d</td><td>%d</td></tr>" % (e(t), v, n_) for _, t, v, n_ in reversed(series))
    table = ('<details class="tbl"><summary>Show as table</summary><table><tr><th>When</th><th>Visitors</th>'
             '<th>Visits</th></tr>%s</table></details>' % rows)
    return '<div class="chart">%s<div class="tip" hidden></div></div>%s' % (svg, table)


def recent_html(rows):
    if not rows:
        return '<p class="empty">No visitors yet. Open the calendar on another phone to see the first one appear.</p>'
    out = ['<ol class="feed">']
    for ts, vid, ev, page, lbl, q, n, src, ref, dev, dur in rows:
        t = datetime.fromtimestamp(ts, IST)
        if ev == "open":
            what = "opened the installed app" if src == "app" else "opened the calendar"
            if page:
                what += " at " + page_name(page)
            what += " from " + ref if ref else ""
        elif ev == "month":
            what = "viewed " + page_name(page)
        elif ev == "date":
            what = "opened " + page_name(page) + (" — " + lbl if lbl else "")
            if src == "search":
                what += " (from search)"
        elif ev == "search":
            what = 'searched “%s” → %s result%s' % (q or "", n or 0, "" if n == 1 else "s")
        elif ev == "view":
            what = "switched to %s view" % (page or "")
        elif ev == "install":
            what = "installed the app"
        elif ev == "bye":
            what = "left after " + fmt_dur(dur)
        else:
            what = ev
        out.append('<li><time>%s</time><span class="who">%s · %s</span><span>%s</span></li>'
                   % (t.strftime("%d %b %I:%M %p"), e((vid or "")[:4]), e(dev or ""), e(what)))
    out.append("</ol>")
    return "".join(out)


CSS = """
:root{color-scheme:light;--bg:#f4f3f0;--s1:#fff;--t1:#191919;--t2:#666;--line:#e4e1da;--grid:#ecebe7;--track:#e4eefb;--s:#257de0;--acc:#f26a1b}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0f1220;--s1:#191919;--t1:#efefef;--t2:#9c9c9c;--line:#2d2d2d;--grid:#262626;--track:#1d2c40;--s:#338ced}}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--t1);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans Devanagari",sans-serif}
.wrap{max-width:760px;margin:0 auto;padding:16px 14px 40px;display:grid;gap:14px}
h1{margin:0;font-size:21px;line-height:1.2}h1 small{display:block;font-size:13px;font-weight:500;color:var(--t2);margin-top:2px}
.hd{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap}
.live{display:inline-flex;align-items:center;gap:6px;font-weight:600;font-size:14px;background:var(--s1);border:1px solid var(--line);padding:6px 12px;border-radius:999px}
.live i{width:8px;height:8px;border-radius:50%;background:var(--t2)}.live.on i{background:#0aac23}
.rg{display:flex;gap:6px;flex-wrap:wrap}
.rg a{padding:8px 14px;border-radius:999px;border:1px solid var(--line);background:var(--s1);color:var(--t1);text-decoration:none;font-weight:600;font-size:14px;min-height:40px;display:inline-flex;align-items:center}
.rg a.on{background:var(--t1);color:var(--s1);border-color:var(--t1)}
.tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
@media(max-width:520px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.tile{background:var(--s1);border:1px solid var(--line);border-radius:14px;padding:12px 14px}
.tl{font-size:13px;color:var(--t2)}.tv{font-size:26px;font-weight:650;line-height:1.2;margin-top:2px}
.dl{display:block;font-size:12px;color:var(--t2);margin-top:2px}
.card{background:var(--s1);border:1px solid var(--line);border-radius:14px;padding:14px}
.card h2{margin:0 0 10px;font-size:16px}.card h2 small{font-weight:500;color:var(--t2);font-size:13px;margin-left:6px}
.card p.note{margin:-6px 0 10px;font-size:13px;color:var(--t2)}
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
@media(max-width:620px){.two{grid-template-columns:minmax(0,1fr)}}
.chart{position:relative}.chart svg{display:block;width:100%;height:auto}
.gl{stroke:var(--grid);stroke-width:1}.bl{stroke:var(--t2);stroke-width:1}
.ax{fill:var(--t2);font-size:12px}
.bar{fill:var(--s)}.hit{fill:transparent;cursor:pointer}.hit:hover{fill:var(--t1);fill-opacity:.06}
.tip{position:absolute;z-index:5;pointer-events:none;background:var(--t1);color:var(--s1);font-size:13px;font-weight:600;padding:6px 10px;border-radius:8px;white-space:nowrap;transform:translate(-50%,-100%)}
.hb{list-style:none;margin:0;padding:0;display:grid;gap:9px}
.hn{display:flex;gap:8px;align-items:baseline;font-size:14px}.hn span:first-child{flex:1;overflow-wrap:anywhere}.hn b{font-weight:650}
.mu{color:var(--t2);font-size:12px;font-weight:400;white-space:nowrap}
.tr{height:8px;border-radius:999px;background:var(--track);margin-top:3px;overflow:hidden}.tr i{display:block;height:100%;border-radius:999px;background:var(--s)}
.empty{color:var(--t2);margin:0;font-size:14px}
.feed{list-style:none;margin:0;padding:0;display:grid}
.feed li{display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 10px;padding:7px 0;border-bottom:1px solid var(--line);font-size:14px}
.feed time{color:var(--t2);font-size:12px;white-space:nowrap}.feed .who{color:var(--t2);font-size:12px;text-align:right}
.feed li>span:last-child{grid-column:1/-1}
.tbl summary{cursor:pointer;color:var(--t2);font-size:13px;margin-top:8px}
.tbl table{width:100%;border-collapse:collapse;font-size:13px;margin-top:6px}.tbl td,.tbl th{padding:4px 6px;border-bottom:1px solid var(--line);text-align:right}.tbl td:first-child,.tbl th:first-child{text-align:left}
.me{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:14px}
.me button{font:inherit;font-weight:600;border:1px solid var(--line);background:var(--s1);color:var(--t1);border-radius:999px;padding:8px 14px;min-height:40px;cursor:pointer}
.foot{font-size:13px;color:var(--t2);text-align:center}.foot a{color:inherit}
"""

JS = """
(function(){
var tip=document.querySelector('.tip'),ch=document.querySelector('.chart');
function show(r){if(!tip)return;var b=ch.getBoundingClientRect(),k=r.getBoundingClientRect();
 tip.textContent=r.getAttribute('data-tip');tip.hidden=false;
 var x=k.left-b.left+k.width/2;x=Math.max(tip.offsetWidth/2,Math.min(b.width-tip.offsetWidth/2,x));
 tip.style.left=x+'px';tip.style.top=(k.top-b.top+4)+'px'}
document.querySelectorAll('.hit').forEach(function(r){r.addEventListener('pointerenter',function(){show(r)});r.addEventListener('click',function(){show(r)})});
if(ch)ch.addEventListener('pointerleave',function(){tip.hidden=true});
var b=document.getElementById('me'),s=document.getElementById('mes');
function upd(){var off=localStorage.getItem('calNoTrack')==='1';s.textContent=off?'This device is NOT counted in these stats.':'Your own visits from this device are counted.';b.textContent=off?'Count this device again':'Don\\'t count my visits on this device'}
b.onclick=function(){if(localStorage.getItem('calNoTrack')==='1')localStorage.removeItem('calNoTrack');else localStorage.setItem('calNoTrack','1');upd()};upd();
})();
"""


def render(store, days, now=None):
    rp = Report(store, days, now)
    t = rp.tiles(rp.d0, rp.d1)
    pv = rp.previous()
    plabel = {1: "yesterday", 7: "prev 7 days", 30: "prev 30 days"}.get(days, "")

    def d(k):
        return delta_html(t[k], pv[k] if pv else None, plabel)

    live = rp.live()
    found, none = rp.searches()
    rng_label = {1: "Today", 7: "Last 7 days", 30: "Last 30 days", 0: "All time"}[days]
    span = "%s – %s" % (rp.d0.strftime("%d %b %Y"), rp.d1.strftime("%d %b %Y")) if days != 1 else rp.d1.strftime("%A %d %b %Y")
    chips = "".join('<a href="?d=%d" class="%s">%s</a>' % (k, "on" if k == days else "", lab)
                    for k, lab in ((1, "Today"), (7, "7 days"), (30, "30 days"), (0, "All time")))
    total_months = sum(v for _, v in rp.months())
    parts = [
        '<div class="hd"><h1>दिनदर्शिका २०२७ — visitors<small>%s · %s · updated %s IST</small></h1>'
        '<span class="live %s"><i></i>%d on the calendar now</span></div>'
        % (e(rng_label), e(span), datetime.fromtimestamp(rp.now, IST).strftime("%I:%M %p"), "on" if live else "", live),
        '<nav class="rg">%s</nav>' % chips,
        '<section class="tiles">%s</section>' % "".join([
            tile("Visitors", fmt_n(t["visitors"]), d("visitors")),
            tile("New visitors", fmt_n(t["new"]), d("new")),
            tile("Visits", fmt_n(t["visits"]), d("visits")),
            tile("Pages viewed", fmt_n(t["pages"]), d("pages")),
            tile("Searches", fmt_n(t["searches"]), d("searches")),
            tile("Avg time per visit", fmt_dur(t["time"]), d("time")),
        ]),
        '<section class="card"><h2>Visitors %s</h2>%s</section>'
        % ("by hour" if days == 1 else "per day", column_chart(rp.series())),
        '<section class="card"><h2>Months viewed<small>%s views</small></h2>%s</section>'
        % (fmt_n(total_months), bars(rp.months(), "No month has been viewed yet.")),
        '<section class="card"><h2>Dates opened<small>top 15 · times opened</small></h2>%s</section>'
        % bars(rp.dates(), "Nobody has tapped a date yet.", extra=lambda r: "· %d visitor%s" % (r[2], "" if r[2] == 1 else "s")),
        '<div class="two"><section class="card"><h2>Searches<small>times searched</small></h2>%s</section>'
        '<section class="card"><h2>Searched but not found</h2><p class="note">Words people typed that matched nothing — worth adding or spelling differently.</p>%s</section></div>'
        % (bars(found, "No searches yet.", extra=lambda r: "· %s result%s" % (r[2], "" if r[2] == 1 else "s")),
           bars(none, "None — every search found something.")),
        '<div class="two"><section class="card"><h2>How dates were opened</h2>%s</section>'
        '<section class="card"><h2>Week view</h2>%s</section></div>'
        % (bars(rp.sources()), bars(rp.views(), "Nobody switched views yet.")),
        '<section class="card"><h2>App<small>visitors</small></h2><p class="note">iPhone installs (Add to Home Screen) are not reported by Safari — they show up as “Opened the installed app”.</p>%s</section>'
        % bars(rp.app(), "Nobody has installed or opened the app yet."),
        '<div class="two"><section class="card"><h2>Devices<small>visitors</small></h2>%s</section>'
        '<section class="card"><h2>Came from<small>visitors</small></h2><p class="note">“Direct” includes WhatsApp and most app links — they do not say where they came from.</p>%s</section></div>'
        % (bars(rp.group("dev", "open")), bars(rp.group("ref", "open", null="Direct / WhatsApp"))),
        '<div class="two"><section class="card"><h2>Phone / computer<small>visitors</small></h2>%s</section>'
        '<section class="card"><h2>Browser<small>visitors</small></h2>%s</section></div>'
        % (bars(rp.group("os", "open")), bars(rp.group("br", "open"))),
        '<section class="card"><h2>Latest activity<small>newest first, all days</small></h2>%s</section>' % recent_html(rp.recent()),
        '<section class="card me"><span id="mes"></span><button id="me" type="button"></button></section>',
        '<p class="foot">Visitors are counted without cookies or names: each browser keeps a random id. '
        'Keep this link private — anyone with it can see these numbers.<br>Developed by Prime Computers</p>',
    ]
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">'
            '<title>Calendar visitors</title><style>%s</style></head><body><main class="wrap">%s</main>'
            '<script>%s</script></body></html>' % (CSS, "".join(parts), JS))


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "calstats"
    sys_version = ""
    store = None
    limiter = RateLimit()

    def log_message(self, fmt, *args):  # keep the journal quiet; no IPs logged
        pass

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def client_ip(self):
        xff = self.headers.get("X-Forwarded-For", "")
        return xff.split(",")[0].strip() or self.client_address[0]

    def do_POST(self):
        if urlsplit(self.path).path != "/hit":
            return self.send(404, b"not found")
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if n <= 0 or n > 2048:
            return self.send(400, b"bad request")
        body = self.rfile.read(n)
        if not self.limiter.ok(self.client_ip()):
            return self.send(429, b"slow down")
        row = parse_hit(body, self.headers.get("User-Agent", ""))
        if row:
            self.store.add(row)
        self.send(204)

    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/hit/health":
            return self.send(200, b"ok")
        m = re.match(r"^/stats/([A-Za-z0-9]+)/?$", u.path)
        if not (CODE and m and hmac.compare_digest(m.group(1), CODE)):
            return self.send(404, b"not found")
        try:
            days = int(parse_qs(u.query).get("d", ["7"])[0])
        except ValueError:
            days = 7
        days = days if days in (0, 1, 7, 30) else 7
        body = render(self.store, days).encode("utf-8")
        self.send(200, body, "text/html; charset=utf-8",
                  {"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"})

    do_HEAD = do_GET


def main():
    if len(CODE) < 8:
        sys.exit("CALSTATS_CODE must be set (8+ letters/digits) — see deploy/setup.sh")
    Handler.store = Store(DB_PATH)
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print("calender-stats on %s:%d, db %s" % (HOST, PORT, DB_PATH), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

"""Build index.html from src/app.html + src/data.js (inlines the data), and sw.js from src/sw.js
(the offline app's file list + a version hash of those files). Run: python build.py"""
import hashlib
import json
from pathlib import Path

root = Path(__file__).parent
app = (root / "src/app.html").read_text(encoding="utf-8")
data = (root / "src/data.js").read_text(encoding="utf-8")
assert "/*DATA*/" in app
(root / "index.html").write_text(app.replace("/*DATA*/", data), encoding="utf-8")
print("index.html built")

# Everything the installed app needs offline. "/" and "/index.html" are the same page.
files = ["index.html", "manifest.webmanifest"]
files += sorted(p.relative_to(root).as_posix() for p in (root / "icons").glob("*.png"))
files += sorted(p.relative_to(root).as_posix() for p in (root / "fonts").glob("*.woff2"))
h = hashlib.sha256()
for f in files:
    h.update(f.encode() + b"\0" + (root / f).read_bytes())
sw = (root / "src/sw.js").read_text(encoding="utf-8")
assert "/*VERSION*/" in sw and "/*ASSETS*/" in sw
sw = sw.replace("/*VERSION*/", h.hexdigest()[:12]).replace("/*ASSETS*/", json.dumps(["/"] + ["/" + f for f in files]))
(root / "sw.js").write_text(sw, encoding="utf-8")
print("sw.js built (%d files, version %s)" % (len(files) + 1, h.hexdigest()[:12]))

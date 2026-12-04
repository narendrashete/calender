"""Build index.html from src/app.html + src/data.js (inlines the data). Run: python build.py"""
from pathlib import Path
root = Path(__file__).parent
app = (root / "src/app.html").read_text(encoding="utf-8")
data = (root / "src/data.js").read_text(encoding="utf-8")
assert "/*DATA*/" in app
(root / "index.html").write_text(app.replace("/*DATA*/", data), encoding="utf-8")
print("index.html built")

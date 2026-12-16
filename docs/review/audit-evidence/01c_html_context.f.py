import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
def ctx(name, pat, width=110, limit=14, flags=0):
    t = (ROOT / "build/gui-data/tools" / name).read_text(encoding="utf-8", errors="replace")
    print("=====", name, pat)
    n = 0
    for m in re.finditer(pat, t, flags):
        s = max(0, m.start() - width); e = min(len(t), m.end() + width)
        print("@%d: %s" % (m.start(), t[s:e].replace("\n", " \\n ")))
        n += 1
        if n >= limit: break
ctx("LUT-to-NP3.html", r"postMessage\s*\(")
ctx("Nikon-Slot-Manager.html", r"postMessage\s*\(")
ctx("LUT-to-NP3.html", r"\.src\s*=\s*url")
ctx("LUT-to-NP3.html", r"\.innerHTML\s*=")
ctx("LUT-to-NP3.html", r"new\s+Image\b")
ctx("LUT-to-NP3.html", r"localStorage", limit=4)
ctx("Nikon-Slot-Manager.html", r"localStorage", limit=8)
ctx("Nikon-Slot-Manager.html", r"showDirectoryPicker", width=90)
ctx("LUT-to-NP3.html", r"Blob\(|createObjectURL", width=60, limit=8)
ctx("LUT-to-NP3.html", r"id=\"third-party-license\"[^<]{0,400}", width=0)
ctx("Nikon-Slot-Manager.html", r"id=\"third-party-license\"[^<]{0,400}", width=0)

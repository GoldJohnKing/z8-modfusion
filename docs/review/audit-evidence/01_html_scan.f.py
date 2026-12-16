"""F 组实验 f01：扫描内嵌 HTML 工具里的外部资源引用与联网调用。只读。"""
from __future__ import annotations
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "Nikon-Slot-Manager.html": ROOT / "build/gui-data/tools/Nikon-Slot-Manager.html",
    "LUT-to-NP3.html": ROOT / "build/gui-data/tools/LUT-to-NP3.html",
}
PATTERNS = {
    "script_src": r'<script\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']',
    "script_href": r'<script\b[^>]*\bhref\s*=\s*["\']([^"\']+)["\']',
    "link_href": r'<link\b[^>]*\bhref\s*=\s*["\']([^"\']+)["\']',
    "img_src": r'<img\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']',
    "img_srcset": r'<img\b[^>]*\bsrcset\s*=\s*["\']([^"\']+)["\']',
    "media_src": r'<(?:source|audio|video|iframe|embed|track)\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']',
    "css_url": r'url\(\s*["\']?([^"\')\s]+)["\']?\s*\)',
    "css_import": r'@import\s+(?:url\()?["\']?([^"\')\s;]+)',
    "fetch_call": r'\bfetch\s*\(',
    "xhr": r'\bXMLHttpRequest\b',
    "websocket": r'\bWebSocket\s*\(',
    "eventsource": r'\bEventSource\s*\(',
    "sendbeacon": r'\bnavigator\.sendBeacon\b',
    "import_dyn": r'(?<![\w.])import\s*\(\s*["\']([^"\']+)["\']',
    "import_static": r'^\s*import\s+[^;]*?from\s*["\']([^"\']+)["\']',
    "new_worker": r'\bnew\s+(?:Worker|SharedWorker|ServiceWorker)\s*\(\s*["\']([^"\']+)["\']',
    "integrity_attr": r'\bintegrity\s*=',
    "meta_csp": r'<meta[^>]+http-equiv\s*=\s*["\']?content-security-policy["\']?[^>]*>',
    "navigator_online": r'\bnavigator\.onLine\b',
    "service_worker": r'serviceWorker',
    "manifest_attr": r'<html[^>]*\bmanifest\s*=',
    "link_rel": r'<link\b[^>]*\brel\s*=\s*["\']([^"\']+)["\']',
    "script_type": r'<script\b[^>]*\btype\s*=\s*["\']([^"\']+)["\']',
}
STR_KEYS = {"script_src", "script_href", "link_href", "img_src", "img_srcset", "media_src",
            "css_url", "css_import", "import_dyn", "import_static", "new_worker",
            "link_rel", "script_type"}
I_KEYS = {"script_src", "script_href", "link_href", "img_src", "img_srcset", "media_src",
          "integrity_attr", "meta_csp", "manifest_attr", "link_rel", "script_type"}


def main() -> int:
    out = {}
    for name, path in FILES.items():
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        info = {
            "path": str(path.relative_to(ROOT)), "size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "starts_with_bom": raw[:3] == b"\xef\xbb\xbf",
            "has_doctype": bool(re.search(r"<!doctype html", text[:2000], re.I)),
            "n_script_tags": len(re.findall(r"<script\b", text, re.I)),
            "n_style_tags": len(re.findall(r"<style\b", text, re.I)),
            "n_link_tags": len(re.findall(r"<link\b", text, re.I)),
            "n_img_tags": len(re.findall(r"<img\b", text, re.I)),
            "ie_conditional_comments": len(re.findall(r"<!--\[if", text)),
            "findings": {},
        }
        for key, pat in PATTERNS.items():
            flags = re.I if key in I_KEYS else 0
            if key == "import_static":
                flags |= re.M
            hits = re.findall(pat, text, flags)
            if hits:
                if key in STR_KEYS:
                    info["findings"][key] = [
                        {"value": k, "count": v} for k, v in Counter(hits).most_common(60)
                    ]
                else:
                    info["findings"][key] = {"count": len(hits)}
        urls = re.findall(r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+", text)
        hosts = Counter(re.sub(r"^https?://([^/]+).*$", r"\1", u) for u in urls)
        info["url_hosts"] = dict(hosts.most_common())
        info["url_samples"] = sorted(set(urls))[:80]
        pr = re.findall(r'["\'(](//[a-z0-9.-]+\.[a-z]{2,}[^"\'\)]*)["\'\)]', text)
        info["protocol_relative"] = sorted(set(pr))[:40]
        data = re.findall(r"data:[a-z]+/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=]+", text)
        info["data_uri_count"] = len(data)
        info["data_uri_bytes"] = sum(len(d) for d in data)
        out[name] = info
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
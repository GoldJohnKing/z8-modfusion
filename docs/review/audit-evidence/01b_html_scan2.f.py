"""F 组实验 f01b：补充扫描内嵌 HTML 的相对资源引用与存储 API 使用。只读。"""
from __future__ import annotations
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
# Q 是引号字符类（双引号或单引号），避免在原始字符串里直接写引号。
Q = r"[\x22\x27]"
PATTERNS = {
    "base_tag": r"<base\b[^>]*>",
    "anchor_href": r"<a\b[^>]*\bhref\s*=\s*" + Q + r"([^" + Q + r"]*)" + Q,
    "anchor_target": r"<a\b[^>]*\btarget\s*=\s*" + Q + r"([^" + Q + r"]*)" + Q,
    "window_open": r"window\.open\s*\(",
    "location_assign": r"\blocation\b\s*\.\s*(?:href\s*=|assign|replace)\s*\(?",
    "js_src_assign": r"\.src\s*=\s*([^;,)]+)",
    "create_script": r"createElement\(\s*" + Q + r"script" + Q + r"\s*\)",
    "create_link": r"createElement\(\s*" + Q + r"link" + Q + r"\s*\)",
    "postmessage": r"\bpostMessage\s*\(",
    "message_listener": r"addEventListener\(\s*" + Q + r"message" + Q,
    "local_storage": r"\blocalStorage\b",
    "session_storage": r"\bsessionStorage\b",
    "indexeddb": r"\bindexedDB\b",
    "show_directory_picker": r"showDirectoryPicker",
    "show_open_file_picker": r"showOpenFilePicker",
    "show_save_file_picker": r"showSaveFilePicker",
    "request_permission": r"requestPermission",
    "user_activation": r"userActivation",
    "eval": r"(?<![\w.])eval\s*\(",
    "new_function": r"new\s+Function\s*\(",
    "inner_html": r"\.innerHTML\s*=",
    "atob": r"\batob\s*\(",
    "font_face": r"new\s+FontFace\b",
    "font_face_css": r"@font-face",
    "navigator_clipboard": r"navigator\.clipboard",
    "script_tag_head": r"<script\b[^>]*>",
    "xlink_href": r"\b(?:xlink:)?href\s*=\s*" + Q + r"([^" + Q + r"]+)" + Q,
    "svg_image": r"<image\b",
    "style_import": r"<style\b[^>]*>@import",
    "audio_ctx": r"AudioContext",
    "form_action": r"<form\b[^>]*\baction\s*=\s*" + Q + r"([^" + Q + r"]*)" + Q,
    "input_src": r"<input\b[^>]*\bsrc\s*=\s*" + Q + r"([^" + Q + r"]+)" + Q,
    "object_data": r"<object\b[^>]*\bdata\s*=\s*" + Q + r"([^" + Q + r"]+)" + Q,
    "inline_event": r"\son[a-z]+\s*=\s*" + Q,
    "srcset_any": r"\bsrcset\s*=",
    "poster": r"\bposter\s*=\s*" + Q + r"([^" + Q + r"]+)" + Q,
    "css_font_src": r"\bsrc\s*:\s*url\(",
    "relative_asset_ref": r"assets/[A-Za-z0-9_.-]+",
}
STR_KEYS = {"anchor_href", "anchor_target", "js_src_assign", "script_tag_head", "xlink_href",
            "form_action", "input_src", "object_data", "poster", "relative_asset_ref"}
I_KEYS = {"base_tag", "anchor_href", "anchor_target", "xlink_href", "form_action", "input_src",
          "object_data", "poster", "style_import"}
out = {}
for name, fp in FILES.items():
    text0 = fp.read_bytes().decode("utf-8", errors="replace")
    info = {"findings": {}}
    for key, pat in PATTERNS.items():
        hits = re.findall(pat, text0, re.I if key in I_KEYS else 0)
        if hits:
            if key in STR_KEYS:
                info["findings"][key] = [{"value": h[:160], "count": c}
                                         for h, c in Counter(hits).most_common(50)]
            else:
                info["findings"][key] = {"count": len(hits)}
    out[name] = info
json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
print()
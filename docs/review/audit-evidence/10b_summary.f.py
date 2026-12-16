"""F 组实验 f10b 汇总：把 jsonl 压成表格，并抽取结构细节。用法：uv run python f10b_summary.py <mode>"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
mode = sys.argv[1] if len(sys.argv) > 1 else "host"
recs = [json.loads(l) for l in (HERE / f"f10b_{mode}.jsonl").read_text(encoding="utf-8").splitlines()]
print(f"# {mode}: {len(recs)} cases; decode OK {sum(1 for r in recs if r.get('decode') == 'OK')}; render OK {sum(1 for r in recs if r.get('render') == 'OK')}; camera M2_OK {sum(1 for r in recs if (r.get('wav') or {}).get('camera_parse', {}).get('status') == 'M2_OK')}")
bad = []
for r in recs:
    w = r.get("wav")
    if not w:
        continue
    st = w["structure"]
    probs = []
    if not st.get("riff_size_matches_file"): probs.append("riff_size!=file")
    if st.get("trailing_bytes"): probs.append(f"trailing={st['trailing_bytes']}")
    if w["camera_parse"]["status"] != "M2_OK": probs.append(w["camera_parse"]["status"])
    f = st.get("fmt") or {}
    if not (f.get("tag") == 1 and f.get("channels") == 2 and f.get("sample_rate") == 48000 and f.get("bits") == 16 and f.get("byte_rate") == 192000 and f.get("block_align") == 4 and f.get("chunk_size") == 16):
        probs.append(f"fmt={f}")
    d = st.get("data") or {}
    if d.get("pad_is_zero") not in (None, True): probs.append("pad_nonzero")
    if d.get("size", 0) % 4: probs.append("data%4")
    if d.get("size", 0) > 288000: probs.append("data>288000")
    if st["file_size"] > 524288: probs.append("file>524288")
    if st.get("chunk_count") != 2: probs.append(f"chunks={st.get('chunk_count')}")
    if not w.get("first_last_zero"): probs.append("first/last not zero")
    if w.get("max_abs_sample", 0) > 32767 or w.get("clipped_samples"): probs.append("clip")
    if r.get("temp_leftovers"): probs.append("leftover")
    if (r.get("export_file") or {}).get("same_as_payload") is False: probs.append("ondisk!=payload")
    if probs:
        bad.append((r["case"], probs))
print("structure problems:", bad if bad else "none")
print()
print("| 输入 | 解码 | 渲染 | 导出帧数 | 相机端模拟 | 峰值 dBFS | 耗时 s |")
print("|---|---|---|---|---|---|---|")
for r in recs:
    dec = r.get("decode"); ren = r.get("render"); w = r.get("wav") or {}
    cam = (w.get("camera_parse") or {}).get("status")
    fr = w.get("pcm_frames")
    pk = w.get("peak_dbfs")
    pk = "全零" if (fr is not None and pk is None) else pk
    dec = "成功" if dec == "OK" else dec.replace("AudioError: ", "报错：")
    ren = "成功" if ren == "OK" else (ren or "未执行").replace("AudioError: ", "报错：")
    print(f"| {r['case']} | {dec} | {ren} | {fr} | {cam} | {pk} | {r['total_s']} |")
print()
for name in ("w_1frames.wav", "w_2frames.wav", "w_3frames.wav", "w_10frames.wav", "w_47frames.wav", "w_100frames.wav", "w_96frames.wav", "w_rate_1hz.wav", "a_1p5s.wav", "w_48frames.wav"):
    for r in recs:
        if r["case"] == name and r.get("clip"):
            print(name, json.dumps(r["clip"], ensure_ascii=False), "wav:", {k: r["wav"].get(k) for k in ("pcm_frames", "max_abs_sample", "peak_dbfs", "nonzero_samples", "first_last_zero", "all_zero")}, "dur", r.get("duration"), "sr", r.get("sample_rate"))
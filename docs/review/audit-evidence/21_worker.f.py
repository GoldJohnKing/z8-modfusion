"""F 组实验 f21 的子进程：python f21_worker.py <default|sel> <out_dir> [--delete-first]"""
from __future__ import annotations
import json, shutil, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from z8aio.models import DEFAULT_SELECTION, normalize_selection  # noqa: E402
from z8aio.release import sha256_file  # noqa: E402
from z8aio_gui import controller  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402

sel_name, out_dir = sys.argv[1], Path(sys.argv[2])
if "--delete-first" in sys.argv and out_dir.exists():
    shutil.rmtree(out_dir)
if sel_name == "default":
    selection = dict(DEFAULT_SELECTION)
else:
    selection = normalize_selection(dict(p.split("=") for p in sel_name.split(",")))
res = load_resources(ROOT / "build" / "gui-data")
t0 = time.monotonic()
r = controller.generate(ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin", res, out_dir, model_selection=selection)
rec = {"sel": sel_name, "result": r.result, "message": r.message, "sha": r.output_sha256, "exit": r.exit_code, "elapsed": round(time.monotonic() - t0, 2)}
snap = {}
for p in sorted(out_dir.rglob("*")) if out_dir.exists() else []:
    rel = str(p.relative_to(out_dir))
    snap[rel] = "dir" if p.is_dir() else (sha256_file(p) if p.suffix == ".bin" else p.stat().st_size)
rec["snapshot_at_return"] = snap
print(json.dumps(rec, ensure_ascii=False))
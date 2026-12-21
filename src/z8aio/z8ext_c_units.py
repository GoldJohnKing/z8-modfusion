"""C 单元导入钩子：让 z8-extended 的 NFP 重定位步骤直接使用上游预编译的 3 个 C 单元。

实测依据（设计文档 v8 的 2.2 节）：z8-extended 的 compat/nfp/relocate_nfp.py 第 1 步用本机
clang 重编 NFP v0.5.2 的 29 个单元，再逐个断言与上游 compiled.json 逐字节一致。上游单元是
Apple clang 21.0.0 编的，本机是 Ubuntu clang 21.1.8。汇编单元逐个通过，C 单元 pixelshift
多出 32 字节，断言失败。precapture、pixelshift、pixelshift-af 这 3 个 C 单元不被重定位，
所以对它们改用上游 Release 工具包里的预编译字节。上游文件一个不改。

做法（设计文档 v8 的 4.2 节）：
1. install(toolkit_dir) 往 sys.meta_path 最前面放一个查找器（finder，导入系统用它查找
   模块）。查找器只认 TARGET_MODULE（patches.z8patch.compiled），别的模块一律不管。
2. 查找器把定位工作交给 importlib.machinery.PathFinder，再给找到的 loader 包一层：模块
   执行完，调用 wrap_compile_unit() 把模块里的 compile_unit 换成包装函数。
3. 包装函数遇到 C_UNITS 里的名字，就读工具包里的字节，先核对三件事。任何一件不成立都抛
   RuntimeError，消息里带单元名：
   - 模块目录和工具包目录的 resources/compiled.json 里，该单元的条目相同；
   - module.source_files(name) 与条目里的 source_sha256 相同，也就是本地源码就是审查过的
     那一份；
   - 工具包文件 toolkit_dir / resource 的字节数和 SHA-256 与条目里的 bytes、sha256 相同。
   compiled.json 缺失或读不出、里面没有该单元的条目、工具包文件缺失，同样抛带单元名的
   RuntimeError。
   其他名字交给原来的 compile_unit，汇编单元仍由上游代码编译和核对。

读文件和三项核对都发生在调用 compile_unit 的时候，不在导入的时候。所以目录下没有
resources/compiled.json 的模块也能正常导入，只要不向它要 C 单元。

调用约定：install(toolkit_dir) 必须在第一次导入 TARGET_MODULE 之前调用。已经在
sys.modules 里的模块不会再执行，钩子不处理它。
"""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import json
import sys
import types
from collections.abc import Callable
from pathlib import Path

C_UNITS: frozenset[str] = frozenset({"precapture", "pixelshift", "pixelshift-af"})
TARGET_MODULE: str = "patches.z8patch.compiled"

# 上游 compile_unit 返回的 meta 有这 7 个键，包装函数按同样的键返回。
_META_KEYS = (
    "bytes",
    "sha256",
    "symbols",
    "source_sha256",
    "compiler",
    "flags",
    "resource",
)

_finder: _CUnitFinder | None = None


def _unit_profile(root: Path, name: str) -> dict:
    """读 root 下 resources/compiled.json 里 name 的条目。

    文件缺失、读不出 JSON，或者里面没有 name 的条目时抛 RuntimeError，消息里带单元名。
    """
    path = root / "resources" / "compiled.json"
    try:
        compiled = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise RuntimeError(f"{name}: cannot read {path}: {err!r}") from err
    try:
        return compiled["units"][name]
    except (KeyError, TypeError, IndexError) as err:
        raise RuntimeError(f"{name}: {path} has no entry for this unit") from err


def wrap_compile_unit(
    module: types.ModuleType, toolkit_dir: Path
) -> Callable[..., tuple[bytes, dict]]:
    """把 module.compile_unit 换成包装函数，返回原函数。本函数自己不读任何文件。"""
    toolkit_dir = Path(toolkit_dir)
    original = module.compile_unit

    def compile_unit(name: str, compiler: str = "clang") -> tuple[bytes, dict]:
        if name not in C_UNITS:
            return original(name, compiler)
        profile = _unit_profile(module.ROOT, name)
        toolkit_profile = _unit_profile(toolkit_dir, name)
        if profile != toolkit_profile:
            raise RuntimeError(
                f"{name}: toolkit compiled.json differs from the module compiled.json"
            )
        if module.source_files(name) != profile["source_sha256"]:
            raise RuntimeError(f"{name}: source files differ from the recipe")
        resource = toolkit_dir / profile["resource"]
        try:
            code = resource.read_bytes()
        except OSError as err:
            raise RuntimeError(f"{name}: cannot read {resource}: {err!r}") from err
        if not (
            len(code) == profile["bytes"] and module.sha(code) == profile["sha256"]
        ):
            raise RuntimeError(f"{name}: prebuilt bytes differ from the profile")
        return code, {key: profile[key] for key in _META_KEYS}

    module.compile_unit = compile_unit
    return original


class _CUnitFinder(importlib.abc.MetaPathFinder):
    """只认 TARGET_MODULE 的查找器：模块执行完，换掉它的 compile_unit。"""

    def __init__(self, toolkit_dir: Path) -> None:
        self._toolkit_dir = toolkit_dir

    def find_spec(self, fullname: str, path=None, target=None):
        if fullname != TARGET_MODULE:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        if spec is None or spec.loader is None:
            return spec
        loader = spec.loader
        exec_module_original = loader.exec_module

        def exec_module(module: types.ModuleType) -> None:
            exec_module_original(module)
            wrap_compile_unit(module, self._toolkit_dir)

        loader.exec_module = exec_module
        return spec


def install(toolkit_dir: Path) -> None:
    """把查找器放到 sys.meta_path 最前面。重复调用不会出现第二个查找器，生效的是最后一次传入的工具包目录。"""
    global _finder
    uninstall()
    _finder = _CUnitFinder(Path(toolkit_dir))
    sys.meta_path.insert(0, _finder)


def uninstall() -> None:
    """拿掉 install() 放进去的查找器。没有装过时什么都不做。"""
    global _finder
    if _finder is None:
        return
    if _finder in sys.meta_path:
        sys.meta_path.remove(_finder)
    _finder = None

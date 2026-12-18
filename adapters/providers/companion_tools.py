"""Pinned metadata and integrity verifier for non-patch companion tools and assets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from framework.core.ids import sha256_file
from framework.upstream.manager import UpstreamManager

_COMPANION_UPSTREAM_IDS: tuple[str, ...] = (
    "z8_qemu_ycx81",
    "nikon_slot_manager",
    "lut_to_np3",
    "z8_qemu",
)
_COMPANION_ASSET_IDS: tuple[str, ...] = ("nfp_v051_f_lut",)


@dataclass(frozen=True)
class CompanionToolRecord:
    """Pinned metadata record for a companion tool repository or binary asset."""

    tool_id: str
    kind: str  # "upstream" | "asset"
    path: str
    pinned_commit: str | None
    category: str
    license: str
    redistribution_status: str
    key_assets: tuple[dict[str, Any], ...] = ()
    helper_scripts: tuple[str, ...] = ()


def _verify_file_entry(
    file_path: Path,
    *,
    name: str,
    expected_size: int | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    if not file_path.is_file():
        return {
            "name": name,
            "path": str(file_path),
            "exists": False,
            "passed": False,
            "expected_size": expected_size,
            "actual_size": None,
            "expected_sha256": expected_sha256,
            "actual_sha256": None,
            "reason": f"file missing: {file_path}",
        }

    actual_size = file_path.stat().st_size
    actual_sha = sha256_file(file_path)
    mismatches: list[str] = []
    if expected_size is not None and actual_size != expected_size:
        mismatches.append(f"size {actual_size} != expected {expected_size}")
    if expected_sha256 is not None and actual_sha != expected_sha256.lower():
        mismatches.append(f"sha256 {actual_sha} != expected {expected_sha256.lower()}")

    passed = len(mismatches) == 0
    return {
        "name": name,
        "path": str(file_path),
        "exists": True,
        "passed": passed,
        "expected_size": expected_size,
        "actual_size": actual_size,
        "expected_sha256": expected_sha256.lower() if expected_sha256 else None,
        "actual_sha256": actual_sha,
        "reason": "; ".join(mismatches) if mismatches else "ok",
    }


class CompanionToolsProvider:
    """Loads pinned metadata and verifies companion tools/assets from the lockfile."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()
        self._manager = UpstreamManager(self.repo_root)
        self._records: dict[str, CompanionToolRecord] = self._load_records()

    def _load_records(self) -> dict[str, CompanionToolRecord]:
        records: dict[str, CompanionToolRecord] = {}
        for uid in _COMPANION_UPSTREAM_IDS:
            locked = self._manager.get_upstream(uid)
            reg = self._manager.get_registry_entry(uid)
            helper_scripts = tuple(
                str(rel) for rel in (reg.entry_points.get("helper_scripts") or ())
            )
            key_assets: list[dict[str, Any]] = []
            # UpstreamManager._merge_manifest keeps string summaries from registry.yaml
            # ahead of structured dicts in upstreams/manifests/<id>.yaml, so read the
            # manifest's input_artifacts directly for verifiable size/sha256 entries.
            manifest_path = self.repo_root / "upstreams" / "manifests" / f"{uid}.yaml"
            raw_artifacts: tuple[Any, ...] = reg.input_artifacts
            if manifest_path.is_file():
                manifest_data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
                if isinstance(manifest_data, dict) and manifest_data.get("input_artifacts"):
                    raw_artifacts = tuple(manifest_data["input_artifacts"])
            for item in raw_artifacts:
                if (
                    isinstance(item, dict)
                    and item.get("name")
                    and (
                        item.get("sha256")
                        or item.get("size") is not None
                        or str(item["name"]) == "LICENSE"
                    )
                ):
                    key_assets.append(dict(item))
            for item in reg.companion_assets:
                if isinstance(item, dict) and item.get("id"):
                    asset = self._manager.get_asset(str(item["id"]))
                    key_assets.append(asset.to_dict())
            records[uid] = CompanionToolRecord(
                tool_id=uid,
                kind="upstream",
                path=locked.path,
                pinned_commit=locked.commit,
                category=locked.category,
                license=locked.license,
                redistribution_status=locked.redistribution_status.value,
                key_assets=tuple(key_assets),
                helper_scripts=helper_scripts,
            )

        for asset_id in _COMPANION_ASSET_IDS:
            asset = self._manager.get_asset(asset_id)
            pinned_commit = (
                self._manager.get_upstream(asset.upstream_id).commit
                if asset.upstream_id
                else None
            )
            records[asset_id] = CompanionToolRecord(
                tool_id=asset_id,
                kind="asset",
                path=asset.path,
                pinned_commit=pinned_commit,
                category=asset.role,
                license=asset.license,
                redistribution_status=asset.redistribution_status.value,
                key_assets=(asset.to_dict(),),
                helper_scripts=(),
            )
        return records

    def list_records(self) -> dict[str, CompanionToolRecord]:
        return dict(self._records)

    def get_record(self, tool_id: str) -> CompanionToolRecord:
        if tool_id not in self._records:
            raise KeyError(
                f"unknown companion tool {tool_id!r}; known: {sorted(self._records)}"
            )
        return self._records[tool_id]

    def verify_all(self) -> dict[str, dict[str, Any]]:
        """Verify pinned commits, helper scripts, and key asset SHA-256 hashes."""
        results: dict[str, dict[str, Any]] = {}

        for tool_id, record in self._records.items():
            failures: list[str] = []
            asset_checks: list[dict[str, Any]] = []

            if record.kind == "upstream":
                up_res = self._manager.verify_upstream(tool_id, check_worktree=True)
                if not up_res.passed:
                    failures.append(up_res.reason)

                repo_dir = self.repo_root / record.path
                for rel_script in record.helper_scripts:
                    chk = _verify_file_entry(
                        repo_dir / rel_script,
                        name=rel_script,
                    )
                    asset_checks.append(chk)
                    if not chk["passed"]:
                        failures.append(f"helper {rel_script}: {chk['reason']}")

                for item in record.key_assets:
                    if "path" in item:
                        # LockedAsset entry (e.g. z8_qemu_binary)
                        asset_path = Path(str(item["path"]))
                        if not asset_path.is_absolute():
                            asset_path = self.repo_root / asset_path
                        chk = _verify_file_entry(
                            asset_path,
                            name=str(item.get("name", asset_path.name)),
                            expected_size=(
                                int(item["size"]) if item.get("size") is not None else None
                            ),
                            expected_sha256=(
                                str(item["sha256"]) if item.get("sha256") else None
                            ),
                        )
                    else:
                        # Repo-relative manifest input_artifact (e.g. Nikon-Slot-Manager.html)
                        name = str(item["name"])
                        chk = _verify_file_entry(
                            repo_dir / name,
                            name=name,
                            expected_size=(
                                int(item["size"]) if item.get("size") is not None else None
                            ),
                            expected_sha256=(
                                str(item["sha256"]) if item.get("sha256") else None
                            ),
                        )
                    asset_checks.append(chk)
                    if not chk["passed"]:
                        failures.append(f"asset {chk['name']}: {chk['reason']}")

                results[tool_id] = {
                    "tool_id": tool_id,
                    "kind": record.kind,
                    "passed": len(failures) == 0,
                    "path": str(repo_dir),
                    "pinned_commit": record.pinned_commit,
                    "actual_commit": up_res.actual_commit,
                    "worktree_clean": up_res.worktree_clean,
                    "license": record.license,
                    "redistribution_status": record.redistribution_status,
                    "assets": asset_checks,
                    "failures": failures,
                }
            else:
                asset_res = self._manager.verify_asset(tool_id)
                if not asset_res.passed:
                    failures.append(asset_res.reason)
                asset_checks.append(
                    {
                        "name": Path(record.path).name,
                        "path": asset_res.path,
                        "exists": asset_res.actual_size is not None,
                        "passed": asset_res.passed,
                        "expected_size": asset_res.expected_size,
                        "actual_size": asset_res.actual_size,
                        "expected_sha256": asset_res.expected_sha256,
                        "actual_sha256": asset_res.actual_sha256,
                        "reason": asset_res.reason,
                    }
                )
                results[tool_id] = {
                    "tool_id": tool_id,
                    "kind": record.kind,
                    "passed": len(failures) == 0,
                    "path": asset_res.path,
                    "pinned_commit": record.pinned_commit,
                    "actual_commit": None,
                    "worktree_clean": None,
                    "license": record.license,
                    "redistribution_status": record.redistribution_status,
                    "assets": asset_checks,
                    "failures": failures,
                }

        return results

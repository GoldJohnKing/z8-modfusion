"""EXPEED 7 PCNNP + QData neural model payload feature generator."""

from __future__ import annotations

from adapters.legacy.real_z8_bridge import is_real_z8_build, load_stock_main
from framework.core.context import BuildContext
from framework.core.ids import sha256_bytes
from framework.knowledge.locator import LocatorMethod
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import DataReplace
from framework.validation.models import TestSpec, ValidationLevel

_SYMBOL_BY_MODEL_KEY: dict[str, tuple[str, int, str]] = {
    "700": (
        "models.pcnnp.700_people",
        1300972,
        "719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061",
    ),
    "740": (
        "models.pcnnp.740_animal",
        1165636,
        "89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286",
    ),
    "744": (
        "models.pcnnp.744_bird",
        1543726,
        "b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8",
    ),
    "750": (
        "models.pcnnp.750_vehicle",
        1130110,
        "aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e",
    ),
    "754": (
        "models.pcnnp.754_airplane",
        1540550,
        "cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f",
    ),
    "qdata_ani": (
        "models.qdata.animal",
        1083248,
        "1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d",
    ),
    "qdata_veh": (
        "models.qdata.vehicle",
        1042864,
        "70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e",
    ),
}


def generate(context: BuildContext) -> list[Modification]:
    opts = context.feature_options("models")
    prov = Provenance(
        source_project="expeed7-models",
        source_revision="ba7270a658793eb3cb0d1136e5aa2241d54ccb0c",
        source_repository="https://github.com/YCX81/expeed7-models",
        license="UNLICENSED",
        analysis_references=("docs/analysis/pcnnp-r17.md",),
        evidence_ids=("device:0xF9CAEA98",),
    )

    if is_real_z8_build(context):
        from z8aio import models as z8_models
        from z8aio import pcnnp as z8_pcnnp
        from z8aio import qdata as z8_qdata

        z8_pcnnp.assert_submodule_pin()
        stock = load_stock_main(context)
        assert context.base_image is not None
        selection = z8_models.normalize_selection(
            {str(k): str(v) for k, v in opts.items()} if opts else None
        )
        # Validate all headers, CRCs, and digests via legacy verifier before emitting Modifications
        z8_models.derive_models(stock, context.base_image, selection=selection)

        mods: list[Modification] = []
        for key in sorted(_SYMBOL_BY_MODEL_KEY):
            variant = selection[key]
            if variant == "stock":
                continue
            sym_id, _default_size, _default_sha = _SYMBOL_BY_MODEL_KEY[key]
            if key in z8_pcnnp.CATEGORIES:
                cat = z8_pcnnp.CATEGORIES[key]
                var = cat.variants[variant]
                assert var.file is not None and var.body_sha256 is not None
                payload_path = z8_pcnnp.MODELS_DIR / var.file
                header_offset = 0x40
                body_len = cat.body
                body_off = cat.offset + cat.header
                new_sha = var.body_sha256
            else:
                cat = z8_qdata.CATEGORIES[key]
                var = cat.variants[variant]
                assert var.file is not None and var.file_sha256 is not None
                payload_path = z8_qdata.MODELS_DIR / var.file
                header_offset = 0
                body_len = cat.body
                body_off = cat.offset
                new_sha = var.file_sha256

            old_sha = sha256_bytes(stock[body_off : body_off + body_len])
            mods.append(
                Modification(
                    modification_id=f"models.payload.{key}.{variant}",
                    feature_id="models",
                    target=TargetSpec(
                        method=LocatorMethod.SEMANTIC_SYMBOL.value,
                        symbol_id=sym_id,
                        size=body_len,
                        expected_preimage_sha256=old_sha,
                    ),
                    operation=DataReplace(
                        payload_id=f"{key}:{variant}",
                        size=body_len,
                        old_sha256=old_sha,
                        new_sha256=new_sha,
                        payload_path=str(payload_path),
                        header_offset=header_offset,
                    ),
                    constraints=("capability:aarch64",),
                    conflict_policy="REJECT",
                    provenance=prov,
                    verification=("model-size-check", "model-sha256-check"),
                    priority=80,
                    tag=f"model:{key}:{variant}",
                )
            )
        return mods

    mods = []
    for key in sorted(_SYMBOL_BY_MODEL_KEY):
        variant = str(opts.get(key, "default"))
        if variant == "stock":
            continue
        sym_id, size, new_sha = _SYMBOL_BY_MODEL_KEY[key]
        mods.append(
            Modification(
                modification_id=f"models.payload.{key}.{variant}",
                feature_id="models",
                target=TargetSpec(
                    method=LocatorMethod.SEMANTIC_SYMBOL.value,
                    symbol_id=sym_id,
                    size=size,
                ),
                operation=DataReplace(
                    payload_id=f"{key}:{variant}",
                    size=size,
                    old_sha256="",
                    new_sha256=new_sha,
                ),
                constraints=("capability:aarch64",),
                conflict_policy="REJECT",
                provenance=prov,
                verification=("model-size-check", "model-sha256-check"),
                priority=80,
                tag=f"model:{key}:{variant}",
            )
        )
    return mods


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="models.payload.integrity",
            feature_id="models",
            level=ValidationLevel.V1,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r32",),
            scope_tags=("model-payload",),
            assertions=("equal-length-body", "sha256-verified", "header-untouched"),
        )
    ]

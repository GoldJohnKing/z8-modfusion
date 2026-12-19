"""ModFusion Native Feature: 5-site firmware identity and terminal Build ID finalizer."""

from .generator import (
    DEFAULT_VERSION,
    FEATURE_ID,
    IdentityLayoutBindings,
    encode_pub_ver_words,
    encode_runtime_identity,
    encode_tail_banner,
    generate,
    get_tests,
    module_name_for_version,
    resolve_identity_bindings,
    validate_version,
)

__all__ = [
    "DEFAULT_VERSION",
    "FEATURE_ID",
    "IdentityLayoutBindings",
    "encode_pub_ver_words",
    "encode_runtime_identity",
    "encode_tail_banner",
    "generate",
    "get_tests",
    "module_name_for_version",
    "resolve_identity_bindings",
    "validate_version",
]

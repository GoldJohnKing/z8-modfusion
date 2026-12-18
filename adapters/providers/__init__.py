"""Non-patch upstream tool, model, and package envelope providers."""

from .companion_tools import CompanionToolRecord, CompanionToolsProvider
from .envelope import EnvelopeProvider
from .expeed7_models import (
    DEFAULT_MODEL_SELECTION,
    EXPEED7_MODELS_PIN,
    MODEL_CATEGORIES,
    TOTAL_MODEL_COMBINATIONS,
    Expeed7ModelsProvider,
    ModelCategorySpec,
    ModelValidationError,
    ModelVariantSpec,
    combination_key,
    iter_all_selections,
    normalize_selection,
    total_combinations,
)
from .nikon_fw_key_tool import NikonFwKeyToolProvider

__all__ = [
    "DEFAULT_MODEL_SELECTION",
    "EXPEED7_MODELS_PIN",
    "MODEL_CATEGORIES",
    "TOTAL_MODEL_COMBINATIONS",
    "CompanionToolRecord",
    "CompanionToolsProvider",
    "EnvelopeProvider",
    "Expeed7ModelsProvider",
    "ModelCategorySpec",
    "ModelValidationError",
    "ModelVariantSpec",
    "NikonFwKeyToolProvider",
    "combination_key",
    "iter_all_selections",
    "normalize_selection",
    "total_combinations",
]

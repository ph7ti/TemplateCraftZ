"""Curated base templates, composable recipes, LLD presets, block catalog and official docs catalog."""

from .base_templates import BASE_TEMPLATES, get_base_template, get_base_templates
from .block_catalog import BLOCK_CATALOG, get_block_catalog
from .docs_catalog import get_doc_topic, get_docs_catalog
from .lld_presets import LLD_PRESETS, get_lld_preset, get_lld_presets
from .recipes import RECIPES, get_recipe, get_recipes
from .wizard import generate_wizard_template, get_wizard_options

__all__ = [
    "BASE_TEMPLATES",
    "BLOCK_CATALOG",
    "LLD_PRESETS",
    "RECIPES",
    "generate_wizard_template",
    "get_base_template",
    "get_base_templates",
    "get_block_catalog",
    "get_doc_topic",
    "get_docs_catalog",
    "get_lld_preset",
    "get_lld_presets",
    "get_recipe",
    "get_recipes",
    "get_wizard_options",
]

"""Compatibility shim re-exporting recipes/examples from core.catalog."""

from core.catalog.recipes import RECIPES as EXAMPLES
from core.catalog.recipes import get_recipe as get_example
from core.catalog.recipes import get_recipes as get_examples

__all__ = ["EXAMPLES", "get_example", "get_examples"]

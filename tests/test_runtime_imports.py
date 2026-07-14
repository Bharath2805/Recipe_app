from __future__ import annotations

import importlib

import pytest


def test_package_main_imports_cleanly_without_loose_module_fallbacks():
    module = importlib.import_module("recipe_appp.main")

    assert callable(module.run)


def test_package_crew_imports_and_defines_five_stage_workflow():
    module = importlib.import_module("recipe_appp.crew")
    app = module.RecipeAppCrew({"validation_mode": "strict"})
    workflow = app.crew()

    assert callable(module.create_recipe_crew)
    assert len(workflow.agents) == 5
    assert len(workflow.tasks) == 5


def test_removed_runtime_module_cannot_be_imported_from_an_archived_path():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("recipe_appp.tools.custom_tool")

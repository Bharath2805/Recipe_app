from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import pytest

import recipe_appp.storage as storage_module
from recipe_appp.storage import RecipeRepository, RecipeStorageError, atomic_write_json


def _append_in_process(arguments):
    path, index = arguments
    return RecipeRepository(path).append({"title": f"P{index}"})


def test_repository_uses_maximum_existing_id_and_preserves_entries(tmp_path):
    path = tmp_path / "recipes.json"
    atomic_write_json(path, [{"id": 2, "title": "A"}, {"id": 9, "title": "B"}])
    repository = RecipeRepository(path)

    saved = repository.append({"title": "C"})

    assert saved["id"] == 10
    assert [item["title"] for item in repository.load()] == ["A", "B", "C"]


def test_repository_does_not_mutate_callers_entry(tmp_path):
    entry = {"title": "A"}
    saved = RecipeRepository(tmp_path / "recipes.json").append(entry)

    assert "id" not in entry
    assert saved["id"] == 1


def test_repository_interface_save_list_get_and_migration_defaults(tmp_path):
    repository = RecipeRepository(tmp_path / "recipes.json")

    saved = repository.save_recipe({"title": "A"})

    assert saved["id"] == 1
    assert saved["schema_version"] == 1
    assert saved["migration_status"] == "current"
    assert repository.list_recipes() == [saved]
    assert repository.get_recipe(1) == saved
    assert repository.get_recipe(999) is None


def test_repository_save_assigns_unique_id_even_when_caller_supplies_duplicate(tmp_path):
    repository = RecipeRepository(tmp_path / "recipes.json")

    first = repository.save_recipe({"id": 7, "title": "A"})
    second = repository.save_recipe({"id": first["id"], "title": "B"})

    assert first["id"] == 1
    assert second["id"] == 2
    assert [item["title"] for item in repository.list_recipes()] == ["A", "B"]


def test_repository_does_not_treat_boolean_ids_as_numbers(tmp_path):
    path = tmp_path / "recipes.json"
    atomic_write_json(path, [{"id": True}, {"id": 4}])

    saved = RecipeRepository(path).append({"title": "C"})

    assert saved["id"] == 5


def test_corrupt_storage_is_a_visible_error(tmp_path):
    path = tmp_path / "recipes.json"
    path.write_text("{broken", encoding="utf-8")

    with pytest.raises(RecipeStorageError, match="Unable to read"):
        RecipeRepository(path).load()


@pytest.mark.parametrize("content", ["", "[", '[{"id": NaN}]', '[{"id": 1, "id": 2}]'])
def test_empty_truncated_non_finite_or_duplicate_key_storage_fails_closed(tmp_path, content):
    path = tmp_path / "recipes.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(RecipeStorageError) as caught:
        RecipeRepository(path).load()

    assert caught.value.code == "invalid_storage_content"
    assert str(tmp_path) not in str(caught.value)


def test_missing_storage_file_is_an_empty_store(tmp_path):
    assert RecipeRepository(tmp_path / "missing.json").load() == []


def test_duplicate_numeric_recipe_ids_are_rejected(tmp_path):
    path = tmp_path / "recipes.json"
    atomic_write_json(path, [{"id": 4}, {"id": 4}])

    with pytest.raises(RecipeStorageError) as caught:
        RecipeRepository(path).load()

    assert caught.value.code == "duplicate_recipe_id"


def test_atomic_write_replaces_complete_json_document(tmp_path):
    path = tmp_path / "data.json"
    atomic_write_json(path, {"value": 1})
    atomic_write_json(path, {"value": 2})

    assert json.loads(path.read_text(encoding="utf-8")) == {"value": 2}
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.regression
def test_non_finite_payload_is_rejected_without_replacing_valid_file(tmp_path):
    path = tmp_path / "data.json"
    atomic_write_json(path, {"value": 1})

    with pytest.raises(RecipeStorageError) as caught:
        atomic_write_json(path, {"value": math.nan})

    assert caught.value.code == "invalid_payload"
    assert json.loads(path.read_text(encoding="utf-8")) == {"value": 1}


@pytest.mark.regression
def test_replace_failure_leaves_previous_file_and_removes_temporary_file(tmp_path, monkeypatch):
    path = tmp_path / "data.json"
    atomic_write_json(path, {"value": 1})

    def fail_replace(_source, _destination):
        raise OSError("simulated interruption")

    monkeypatch.setattr(storage_module.os, "replace", fail_replace)

    with pytest.raises(RecipeStorageError) as caught:
        atomic_write_json(path, {"value": 2})

    assert caught.value.code == "storage_write_failure"
    assert json.loads(path.read_text(encoding="utf-8")) == {"value": 1}
    assert not [item for item in tmp_path.iterdir() if item.name.endswith(".tmp")]


@pytest.mark.concurrency
def test_concurrent_appends_assign_unique_ids_without_lost_writes(tmp_path):
    repository = RecipeRepository(tmp_path / "recipes.json")

    with ThreadPoolExecutor(max_workers=8) as executor:
        saved = list(executor.map(lambda index: repository.append({"title": f"R{index}"}), range(40)))

    loaded = repository.load()
    assert len(loaded) == 40
    assert sorted(item["id"] for item in saved) == list(range(1, 41))
    assert {item["title"] for item in loaded} == {f"R{index}" for index in range(40)}


@pytest.mark.concurrency
def test_cross_process_appends_use_the_same_lock_and_atomic_store(tmp_path):
    path = tmp_path / "recipes.json"

    with ProcessPoolExecutor(max_workers=4) as executor:
        saved = list(executor.map(_append_in_process, [(path, index) for index in range(20)]))

    loaded = RecipeRepository(path).load()
    assert len(loaded) == 20
    assert sorted(item["id"] for item in saved) == list(range(1, 21))
    assert {item["title"] for item in loaded} == {f"P{index}" for index in range(20)}


@pytest.mark.concurrency
def test_reads_during_rapid_writes_observe_only_complete_documents(tmp_path):
    repository = RecipeRepository(tmp_path / "recipes.json")
    repository.append({"title": "initial"})

    def writer(index):
        return repository.append({"title": f"R{index}"})

    def reader(_index):
        loaded = repository.load()
        assert all(isinstance(item, dict) and isinstance(item.get("id"), int) for item in loaded)
        return len(loaded)

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(writer, index) for index in range(25)]
        futures.extend(executor.submit(reader, index) for index in range(100))
        results = [future.result() for future in futures]

    assert repository.load()[-1]["id"] == 26
    assert all(isinstance(result, (dict, int)) for result in results)


def test_invalid_current_recipe_record_is_not_saved(tmp_path, recipe_factory):
    invalid_recipe = recipe_factory(ingredients=[])
    repository = RecipeRepository(tmp_path / "recipes.json")

    with pytest.raises(RecipeStorageError) as caught:
        repository.append({"status": "complete", "result": invalid_recipe})

    assert caught.value.code == "invalid_record"
    assert repository.load() == []


def test_legacy_storage_record_loads_without_hidden_mutation(tmp_path):
    path = tmp_path / "recipes.json"
    legacy = [{"id": "legacy-1", "result": {"raw_result": "{broken"}}]
    atomic_write_json(path, legacy)

    loaded = RecipeRepository(path).load()

    assert loaded == legacy


@pytest.mark.security
def test_symbolic_link_destination_is_rejected_without_touching_target(tmp_path):
    target = tmp_path / "target.json"
    link = tmp_path / "recipes.json"
    atomic_write_json(target, [{"id": 1}])
    link.symlink_to(target)

    with pytest.raises(RecipeStorageError) as caught:
        RecipeRepository(link).append({"title": "unsafe"})

    assert caught.value.code == "unsafe_storage_path"
    assert json.loads(target.read_text(encoding="utf-8")) == [{"id": 1}]


def test_storage_permission_failure_is_controlled(tmp_path, monkeypatch):
    path = tmp_path / "data.json"

    def deny(*_args, **_kwargs):
        raise PermissionError("/private/storage should not leak")

    monkeypatch.setattr(storage_module.tempfile, "NamedTemporaryFile", deny)

    with pytest.raises(RecipeStorageError) as caught:
        atomic_write_json(path, {"value": 1})

    assert caught.value.code == "storage_write_failure"
    assert "/private/storage" not in str(caught.value)


def test_unicode_and_large_content_round_trip(tmp_path):
    path = tmp_path / "data.json"
    payload = {"title": "Crème 🌶", "body": "x" * 500_000}

    atomic_write_json(path, payload)

    assert json.loads(path.read_text(encoding="utf-8")) == payload

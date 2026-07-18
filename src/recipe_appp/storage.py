from __future__ import annotations

import fcntl
import json
import os
import tempfile
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterator, Protocol

from .paths import RUNTIME_RECIPES_FILE
from .serialization import strict_json_loads


class RecipeStorageError(RuntimeError):
    def __init__(self, message: str, *, code: str = "storage_error") -> None:
        super().__init__(message)
        self.code = code


class RecipeRepositoryProtocol(Protocol):
    """Storage boundary that can later be backed by a database adapter."""

    def list_recipes(self) -> list[dict[str, Any]]: ...

    def get_recipe(self, recipe_id: int) -> dict[str, Any] | None: ...

    def save_recipe(self, recipe: dict[str, Any]) -> dict[str, Any]: ...


def _reject_symlink(path: Path, *, description: str) -> None:
    if path.is_symlink():
        raise RecipeStorageError(
            f"Unable to use {description}: symbolic links are not supported.",
            code="unsafe_storage_path",
        )


@contextmanager
def _exclusive_lock(path: Path) -> Iterator[None]:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = path.with_suffix(path.suffix + ".lock")
        _reject_symlink(lock_path, description="recipe store lock")
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    except RecipeStorageError:
        raise
    except OSError as exc:
        raise RecipeStorageError(
            "Unable to lock the recipe store.",
            code="storage_lock_failure",
        ) from exc


def atomic_write_text(path: Path | str, text: str) -> None:
    destination = Path(path)
    if not isinstance(text, str):
        raise RecipeStorageError("Unable to write data: content must be text.", code="invalid_payload")
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        _reject_symlink(destination, description="storage destination")
    except OSError as exc:
        raise RecipeStorageError(
            "Unable to prepare the storage destination.",
            code="storage_permission_failure",
        ) from exc
    temporary_name = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_name = temporary.name
            temporary.write(text)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_name, destination)
    except OSError as exc:
        if temporary_name:
            try:
                Path(temporary_name).unlink(missing_ok=True)
            except OSError:
                pass
        raise RecipeStorageError(
            "Unable to write the storage file; the previous file was left intact when possible.",
            code="storage_write_failure",
        ) from exc
    # os.replace committed the new content; the directory fsync only hardens
    # durability, so its failure must not be reported as a failed write.
    try:
        directory_fd = os.open(destination.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except OSError:
        pass


def atomic_write_json(path: Path | str, payload: Any) -> None:
    try:
        serialized = json.dumps(
            payload,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ) + "\n"
    except (TypeError, ValueError) as exc:
        raise RecipeStorageError(
            "Unable to write JSON: payload contains unsupported values.",
            code="invalid_payload",
        ) from exc
    atomic_write_text(path, serialized)


class RecipeRepository:
    """Shared local server-side JSON storage with locked atomic appends."""

    def __init__(self, path: Path | str = RUNTIME_RECIPES_FILE) -> None:
        self.path = Path(path)

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            _reject_symlink(self.path, description="recipe store")
            payload = strict_json_loads(self.path.read_text(encoding="utf-8"))
        except RecipeStorageError:
            raise
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise RecipeStorageError(
                "Unable to read recipe store: content is unavailable or invalid JSON.",
                code="invalid_storage_content",
            ) from exc
        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise RecipeStorageError(
                "Recipe store must contain an array of objects.",
                code="invalid_storage_schema",
            )
        numeric_ids = [
            item["id"]
            for item in payload
            if isinstance(item.get("id"), int) and not isinstance(item.get("id"), bool)
        ]
        if len(numeric_ids) != len(set(numeric_ids)):
            raise RecipeStorageError(
                "Recipe store contains duplicate numeric recipe IDs.",
                code="duplicate_recipe_id",
            )
        return payload

    def list_recipes(self) -> list[dict[str, Any]]:
        return self.load()

    def get_recipe(self, recipe_id: int) -> dict[str, Any] | None:
        for item in self.load():
            if item.get("id") == recipe_id:
                return item
        return None

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        return self.save_recipe(entry)

    def save_recipe(self, recipe: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(recipe, dict):
            raise RecipeStorageError("Recipe entry must be an object.", code="invalid_record")
        result = recipe.get("result")
        if result is not None:
            from .models import validate_recipe_json_structure

            validation = validate_recipe_json_structure(result)
            if not validation["valid"]:
                raise RecipeStorageError(
                    "Recipe entry failed the current recipe contract and was not saved.",
                    code="invalid_record",
                )
        with _exclusive_lock(self.path):
            recipes = self.load()
            numeric_ids: list[int] = []
            for item in recipes:
                identifier = item.get("id")
                if isinstance(identifier, int) and not isinstance(identifier, bool):
                    numeric_ids.append(identifier)
            saved_entry = deepcopy(recipe)
            saved_entry["id"] = max(numeric_ids, default=0) + 1
            saved_entry.setdefault("schema_version", 1)
            saved_entry.setdefault("migration_status", "current")
            recipes.append(saved_entry)
            atomic_write_json(self.path, recipes)
            return saved_entry

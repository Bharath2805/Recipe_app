from __future__ import annotations

import asyncio
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

import recipe_appp.api as api_module
import recipe_appp.service as service_module
from recipe_appp.api import (
    MAX_PAYLOAD_BYTES,
    MAX_RECIPES_PAGE_SIZE,
    _BodySizeLimitMiddleware,
    _JobManager,
    app,
    mocked_recipe_request,
)
from recipe_appp.models import ValidationMode
from recipe_appp.service import RecipeBackend, RecipeServiceResponse, StorageResult

TERMINAL = {"succeeded", "failed", "cancelled"}


# --------------------------------------------------------------------------- #
# Test doubles                                                                #
# --------------------------------------------------------------------------- #
class _ControlledBackend:
    """Backend double whose generation can be paused on a gate.

    Records generate/persist calls so tests can assert that persistence is
    deferred until after the final cancellation check.
    """

    def __init__(self, *, gate: threading.Event | None = None) -> None:
        self.generate_calls = 0
        self.persist_calls = 0
        self.gate = gate
        self.entered = threading.Event()

    def generate(self, request) -> RecipeServiceResponse:
        self.generate_calls += 1
        self.entered.set()
        if self.gate is not None:
            assert self.gate.wait(timeout=5), "generation gate was never released"
        return RecipeServiceResponse(
            status="complete",
            mode=request.mode,
            recipe={"title": "Controlled"},
            storage_result=StorageResult(attempted=False, saved=False),
        )

    def persist(self, request, response: RecipeServiceResponse) -> RecipeServiceResponse:
        self.persist_calls += 1
        return response.model_copy(
            update={"storage_result": StorageResult(attempted=True, saved=True, saved_id=42)}
        )


class _Clock:
    """Deterministic, manually-advanced monotonic clock for retention tests."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float = 1.0) -> None:
        self.t += seconds


def _wait_terminal(manager: _JobManager, job_id: str, timeout: float = 5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        snapshot = manager.get(job_id)
        if snapshot is not None and snapshot.status in TERMINAL:
            return snapshot
        time.sleep(0.01)
    raise AssertionError("job did not reach a terminal state")


# --------------------------------------------------------------------------- #
# create() snapshot is taken under the lock                                    #
# --------------------------------------------------------------------------- #
def test_create_returns_a_coherent_snapshot_under_lock():
    gate = threading.Event()
    backend = _ControlledBackend(gate=gate)
    manager = _JobManager(backend_factory=lambda: backend, max_workers=1)
    try:
        snapshot = manager.create("rid", mocked_recipe_request(persist=False))
        # The initial payload must be internally consistent: an active state that
        # advertises itself as cancellable, never a torn mix.
        assert snapshot.status in {"queued", "running"}
        assert snapshot.cancellable is True
        assert snapshot.job_id
        assert snapshot.result is None
    finally:
        gate.set()
        manager._executor.shutdown(wait=True)


# --------------------------------------------------------------------------- #
# Terminal-job retention (TTL + max count); active jobs never pruned           #
# --------------------------------------------------------------------------- #
def test_terminal_jobs_expire_after_ttl():
    clock = _Clock()
    manager = _JobManager(
        backend_factory=_ControlledBackend,
        max_workers=1,
        completed_ttl_seconds=100.0,
        clock=clock,
    )
    snapshot = manager.create("rid", mocked_recipe_request(persist=False))
    _wait_terminal(manager, snapshot.job_id)

    assert manager.get(snapshot.job_id) is not None  # fresh terminal job retained
    clock.advance(101)
    assert manager.get(snapshot.job_id) is None  # expired past the TTL


def test_completed_jobs_are_capped_by_max_count():
    clock = _Clock()
    manager = _JobManager(
        backend_factory=_ControlledBackend,
        max_workers=1,
        max_completed_jobs=2,
        completed_ttl_seconds=1e9,
        clock=clock,
    )
    job_ids = []
    for index in range(4):
        clock.advance(1)  # distinct finished_at values for deterministic ordering
        snapshot = manager.create(f"rid-{index}", mocked_recipe_request(persist=False))
        _wait_terminal(manager, snapshot.job_id)
        job_ids.append(snapshot.job_id)

    manager.get(job_ids[-1])  # trigger a final prune pass
    present = [job_id for job_id in job_ids if manager.get(job_id) is not None]
    assert present == job_ids[-2:]  # only the two most-recent terminal jobs survive


def test_active_jobs_are_never_pruned():
    clock = _Clock()
    gate = threading.Event()
    backend = _ControlledBackend(gate=gate)
    manager = _JobManager(
        backend_factory=lambda: backend,
        max_workers=1,
        max_completed_jobs=0,
        completed_ttl_seconds=1.0,
        clock=clock,
    )
    try:
        snapshot = manager.create("rid", mocked_recipe_request(persist=False))
        assert backend.entered.wait(timeout=5)  # running, blocked on the gate

        clock.advance(10_000)  # far beyond any TTL
        live = manager.get(snapshot.job_id)
        assert live is not None and live.status == "running"
    finally:
        gate.set()
        manager._executor.shutdown(wait=True)


@pytest.mark.concurrency
def test_job_manager_is_thread_safe_under_concurrent_access():
    manager = _JobManager(backend_factory=_ControlledBackend, max_workers=4, max_completed_jobs=8)
    errors: list[Exception] = []

    def worker() -> None:
        try:
            for _ in range(15):
                snapshot = manager.create("rid", mocked_recipe_request(persist=False))
                manager.get(snapshot.job_id)
                manager.cancel(snapshot.job_id)
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # Primary assertion: no lost-update, KeyError, or deadlock under contention.
    assert errors == []

    # Drain in-flight jobs, then trigger one prune pass so the retention bound is
    # evaluated when every job has reached a terminal state.
    manager._executor.shutdown(wait=True)
    manager.get("prune-trigger")
    with manager._lock:
        terminal = [job for job in manager._jobs.values() if job.status in TERMINAL]
    assert len(terminal) <= 8


# --------------------------------------------------------------------------- #
# Persistence-safe cancellation                                                #
# --------------------------------------------------------------------------- #
def test_cancel_during_generation_leaves_no_saved_recipe():
    gate = threading.Event()
    backend = _ControlledBackend(gate=gate)
    manager = _JobManager(backend_factory=lambda: backend, max_workers=1)
    snapshot = manager.create("rid", mocked_recipe_request(persist=True))
    assert backend.entered.wait(timeout=5), "generation never started"

    # Cancel while generation is in flight, then let generation finish.
    manager.cancel(snapshot.job_id)
    gate.set()

    final = _wait_terminal(manager, snapshot.job_id)
    assert final.status == "cancelled"
    assert final.result is None
    # Persistence is the only writer in the async flow; it must not have run.
    assert backend.persist_calls == 0


def test_cancel_before_execution_never_generates():
    gate = threading.Event()
    backend = _ControlledBackend(gate=gate)
    manager = _JobManager(backend_factory=lambda: backend, max_workers=1)
    try:
        running = manager.create("rid-a", mocked_recipe_request(persist=False))
        assert backend.entered.wait(timeout=5)  # worker is occupied by job A

        queued = manager.create("rid-b", mocked_recipe_request(persist=False))
        cancelled = manager.cancel(queued.job_id)
        assert cancelled is not None and cancelled.status == "cancelled"

        gate.set()
        _wait_terminal(manager, running.job_id)
        # Only job A ever generated; the queued job was cancelled before starting.
        assert backend.generate_calls == 1
    finally:
        gate.set()
        manager._executor.shutdown(wait=True)


def test_successful_job_persists_when_requested():
    backend = _ControlledBackend()
    manager = _JobManager(backend_factory=lambda: backend, max_workers=1)
    snapshot = manager.create("rid", mocked_recipe_request(persist=True))
    final = _wait_terminal(manager, snapshot.job_id)
    assert final.status == "succeeded"
    assert backend.persist_calls == 1
    assert final.result is not None and final.result.storage_result.saved is True


def test_successful_job_without_persist_does_not_persist():
    backend = _ControlledBackend()
    manager = _JobManager(backend_factory=lambda: backend, max_workers=1)
    snapshot = manager.create("rid", mocked_recipe_request(persist=False))
    final = _wait_terminal(manager, snapshot.job_id)
    assert final.status == "succeeded"
    assert backend.persist_calls == 0


def _capture_repo(monkeypatch):
    captured: dict = {}

    class _CaptureRepo:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def save_recipe(self, entry):
            captured["entry"] = entry
            return {**entry, "id": 1}

    monkeypatch.setattr(service_module, "RecipeRepository", _CaptureRepo)
    return captured


def test_persist_records_flexible_suggested_cuisine(monkeypatch):
    captured = _capture_repo(monkeypatch)
    backend = RecipeBackend(require_openai_key=False)
    request = mocked_recipe_request(mode=ValidationMode.FLEXIBLE, persist=True)  # cuisine WORLD
    response = RecipeServiceResponse(
        status="complete",
        mode=ValidationMode.FLEXIBLE,
        recipe={"title": "Suggested"},
        validation_result={"suggested_cuisine": "ITALIAN"},
        storage_result=StorageResult(attempted=False, saved=False),
    )
    out = backend.persist(request, response)
    assert out.storage_result.saved is True
    # The persisted record reflects the cuisine the recipe was generated for.
    assert captured["entry"]["inputs"]["cuisine"] == "ITALIAN"


def test_persist_keeps_request_cuisine_for_non_flexible(monkeypatch):
    captured = _capture_repo(monkeypatch)
    backend = RecipeBackend(require_openai_key=False)
    request = mocked_recipe_request(mode=ValidationMode.STRICT, persist=True)  # cuisine WORLD
    response = RecipeServiceResponse(
        status="complete",
        mode=ValidationMode.STRICT,
        recipe={"title": "Strict"},
        validation_result={"suggested_cuisine": "ITALIAN"},
        storage_result=StorageResult(attempted=False, saved=False),
    )
    backend.persist(request, response)
    # STRICT does not override the cuisine (matches the crew's own persistence).
    assert captured["entry"]["inputs"]["cuisine"] == "WORLD"


def test_persist_reports_attempted_for_failed_persist_requested_response():
    backend = RecipeBackend(require_openai_key=False)
    request = mocked_recipe_request(persist=True)
    failed = RecipeServiceResponse(
        status="workflow_failure",
        mode=request.mode,
        storage_result=StorageResult(attempted=False, saved=False),
    )
    out = backend.persist(request, failed)
    # Consistent with the synchronous generate() path: attempted reflects intent.
    assert out.storage_result.attempted is True
    assert out.storage_result.saved is False


def test_persist_is_a_noop_when_not_requested():
    backend = RecipeBackend(require_openai_key=False)
    request = mocked_recipe_request(persist=False)
    response = RecipeServiceResponse(
        status="complete",
        mode=request.mode,
        recipe={"title": "X"},
        storage_result=StorageResult(attempted=False, saved=False),
    )
    out = backend.persist(request, response)
    assert out.storage_result.attempted is False
    assert out.storage_result.saved is False


# --------------------------------------------------------------------------- #
# Request body-size enforcement (ASGI middleware)                              #
# --------------------------------------------------------------------------- #
class _EchoApp:
    def __init__(self) -> None:
        self.received: bytes | None = None

    async def __call__(self, scope, receive, send) -> None:
        body = b""
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            body += message.get("body", b"")
            if not message.get("more_body", False):
                break
        self.received = body
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def _run_middleware(headers, body_messages):
    app_stub = _EchoApp()
    middleware = _BodySizeLimitMiddleware(app_stub, max_bytes=MAX_PAYLOAD_BYTES)
    scope = {
        "type": "http",
        "method": "POST",
        "headers": [(key.encode("latin-1"), value.encode("latin-1")) for key, value in headers],
    }
    sent: list[dict] = []

    async def main() -> None:
        pending = list(body_messages)

        async def receive():
            if pending:
                return pending.pop(0)
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        await middleware(scope, receive, send)

    asyncio.run(main())
    status_code = next((m["status"] for m in sent if m["type"] == "http.response.start"), None)
    return status_code, sent, app_stub


def _error_body(sent):
    raw = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return json.loads(raw)


def test_body_within_limit_passes_through():
    body = b"x" * 100
    status_code, _sent, app_stub = _run_middleware(
        [("content-length", "100")],
        [{"type": "http.request", "body": body, "more_body": False}],
    )
    assert status_code == 200
    assert app_stub.received == body


def test_body_exactly_at_limit_is_allowed():
    body = b"x" * MAX_PAYLOAD_BYTES
    status_code, _sent, app_stub = _run_middleware(
        [("content-length", str(MAX_PAYLOAD_BYTES))],
        [{"type": "http.request", "body": body, "more_body": False}],
    )
    assert status_code == 200
    assert app_stub.received == body


def test_oversized_declared_content_length_is_rejected():
    status_code, sent, app_stub = _run_middleware(
        [("content-length", str(MAX_PAYLOAD_BYTES + 1))],
        [{"type": "http.request", "body": b"x", "more_body": False}],
    )
    assert status_code == 413
    assert app_stub.received is None
    assert _error_body(sent)["error"]["code"] == "payload_too_large"


def test_missing_content_length_streamed_body_over_limit_is_rejected():
    half = MAX_PAYLOAD_BYTES // 2 + 1
    status_code, _sent, app_stub = _run_middleware(
        [],  # no content-length: only actual bytes can catch this
        [
            {"type": "http.request", "body": b"x" * half, "more_body": True},
            {"type": "http.request", "body": b"x" * half, "more_body": False},
        ],
    )
    assert status_code == 413
    assert app_stub.received is None


def test_malformed_content_length_is_400_not_500():
    status_code, sent, app_stub = _run_middleware(
        [("content-length", "not-a-number")],
        [{"type": "http.request", "body": b"x", "more_body": False}],
    )
    assert status_code == 400
    assert app_stub.received is None
    assert _error_body(sent)["error"]["code"] == "invalid_content_length"


def test_streamed_body_within_limit_is_reassembled():
    status_code, _sent, app_stub = _run_middleware(
        [],
        [
            {"type": "http.request", "body": b"a" * 10, "more_body": True},
            {"type": "http.request", "body": b"b" * 10, "more_body": False},
        ],
    )
    assert status_code == 200
    assert app_stub.received == b"a" * 10 + b"b" * 10


def test_oversized_post_is_rejected_end_to_end():
    client = TestClient(app)
    oversized = "x" * (MAX_PAYLOAD_BYTES + 1024)
    response = client.post(
        "/api/v1/recipes/validate",
        content=oversized,
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_oversized_post_reject_carries_cors_header():
    # The size-limit rejection must still flow through CORS so a browser can read
    # the structured 413 for a cross-origin request.
    client = TestClient(app)
    oversized = "x" * (MAX_PAYLOAD_BYTES + 1024)
    response = client.post(
        "/api/v1/recipes/validate",
        content=oversized,
        headers={"content-type": "application/json", "origin": "http://localhost:3000"},
    )
    assert response.status_code == 413
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_normal_post_is_not_blocked_by_the_limit():
    client = TestClient(app)
    response = client.post("/api/v1/recipes/validate", json={"ingredients": ["apple"]})
    assert response.status_code != 413


# --------------------------------------------------------------------------- #
# Recipe pagination                                                            #
# --------------------------------------------------------------------------- #
def _client_with_recipes(monkeypatch, items):
    class _FakeRepo:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def list_recipes(self):
            return [dict(item) for item in items]

    monkeypatch.setattr(api_module, "RecipeRepository", _FakeRepo)
    return TestClient(app)


def test_recipes_default_returns_all_backward_compatible(monkeypatch):
    items = [{"id": i, "title": f"R{i}"} for i in range(1, 6)]
    client = _client_with_recipes(monkeypatch, items)
    body = client.get("/api/v1/recipes").json()
    assert body["count"] == 5
    assert [item["id"] for item in body["items"]] == [1, 2, 3, 4, 5]
    assert body["pagination"]["total"] == 5
    assert body["pagination"]["has_more"] is False


def test_recipes_first_page(monkeypatch):
    items = [{"id": i} for i in range(1, 6)]
    client = _client_with_recipes(monkeypatch, items)
    body = client.get("/api/v1/recipes?limit=2&offset=0").json()
    assert [item["id"] for item in body["items"]] == [1, 2]
    assert body["count"] == 5  # total is preserved for the "N saved" display
    assert body["pagination"] == {
        "limit": 2,
        "offset": 0,
        "count": 2,
        "total": 5,
        "has_more": True,
    }


def test_recipes_middle_and_last_pages(monkeypatch):
    items = [{"id": i} for i in range(1, 6)]
    client = _client_with_recipes(monkeypatch, items)
    middle = client.get("/api/v1/recipes?limit=2&offset=2").json()
    assert [item["id"] for item in middle["items"]] == [3, 4]
    assert middle["pagination"]["has_more"] is True

    last = client.get("/api/v1/recipes?limit=2&offset=4").json()
    assert [item["id"] for item in last["items"]] == [5]
    assert last["pagination"]["has_more"] is False


def test_recipes_empty_collection(monkeypatch):
    client = _client_with_recipes(monkeypatch, [])
    body = client.get("/api/v1/recipes?limit=10").json()
    assert body["items"] == []
    assert body["count"] == 0
    assert body["pagination"]["has_more"] is False


def test_recipes_offset_beyond_end_is_empty(monkeypatch):
    items = [{"id": i} for i in range(1, 4)]
    client = _client_with_recipes(monkeypatch, items)
    body = client.get("/api/v1/recipes?limit=2&offset=10").json()
    assert body["items"] == []
    assert body["pagination"]["has_more"] is False


def test_recipes_invalid_pagination_values_are_rejected(monkeypatch):
    client = _client_with_recipes(monkeypatch, [{"id": 1}])
    assert client.get("/api/v1/recipes?limit=0").status_code == 422
    assert client.get(f"/api/v1/recipes?limit={MAX_RECIPES_PAGE_SIZE + 1}").status_code == 422
    assert client.get("/api/v1/recipes?offset=-1").status_code == 422


def test_recipes_max_page_size_is_enforced(monkeypatch):
    items = [{"id": i} for i in range(1, 130)]
    client = _client_with_recipes(monkeypatch, items)
    body = client.get(f"/api/v1/recipes?limit={MAX_RECIPES_PAGE_SIZE}").json()
    assert len(body["items"]) == MAX_RECIPES_PAGE_SIZE
    assert body["pagination"]["has_more"] is True


def test_recipes_pagination_is_deterministic_without_gaps_or_dupes(monkeypatch):
    items = [{"id": i} for i in [5, 3, 1, 4, 2]]  # deliberately unordered
    client = _client_with_recipes(monkeypatch, items)
    collected = []
    for offset in (0, 2, 4):
        page = client.get(f"/api/v1/recipes?limit=2&offset={offset}").json()
        collected.extend(item["id"] for item in page["items"])
    assert collected == [1, 2, 3, 4, 5]  # sorted, no gaps, no duplicates

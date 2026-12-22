"""Тесты бэкенда для лабораторной 3 (CI/CD).

Тесты не требуют реальной БД: подключение подменяется через monkeypatch.
"""
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app as backend  # noqa: E402


class FakeCursor:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.executed = []
        self.cursor_factory = None
        self._row = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if "INSERT INTO notes" in sql:
            self._row = {
                "id": 1,
                "text": params[0],
                "created_at": "2026-01-01T00:00:00+00:00",
            }

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self._row


class FakeConnection:
    def __init__(self, rows=None):
        self.cursor_obj = FakeCursor(rows)
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self, cursor_factory=None):
        self.cursor_obj.cursor_factory = cursor_factory
        return self.cursor_obj

    def commit(self):
        self.committed = True


@pytest.fixture
def client():
    backend.app.config.update(TESTING=True)
    with backend.app.test_client() as test_client:
        yield test_client


def test_health_returns_ok(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_unknown_route_returns_404(client):
    assert client.get("/api/unknown").status_code == 404


@pytest.mark.parametrize("payload", [{}, {"text": ""}, {"text": "   "}])
def test_add_note_requires_text(client, payload):
    response = client.post("/api/notes", json=payload)

    assert response.status_code == 400
    assert response.get_json() == {"error": "text is required"}


def test_add_note_saves_trimmed_text(client, monkeypatch):
    fake_conn = FakeConnection()
    monkeypatch.setattr(backend, "get_conn", lambda: fake_conn)

    response = client.post("/api/notes", json={"text": "  купить хлеб  "})

    assert response.status_code == 201
    data = response.get_json()
    assert data["id"] == 1
    assert data["text"] == "купить хлеб"
    assert fake_conn.committed is True
    sql, params = fake_conn.cursor_obj.executed[0]
    assert "INSERT INTO notes" in sql
    assert params == ("купить хлеб",)


def test_list_notes_returns_rows(client, monkeypatch):
    rows = [
        {"id": 2, "text": "вторая", "created_at": "2026-01-02T00:00:00+00:00"},
        {"id": 1, "text": "первая", "created_at": "2026-01-01T00:00:00+00:00"},
    ]
    fake_conn = FakeConnection(rows=rows)
    monkeypatch.setattr(backend, "get_conn", lambda: fake_conn)

    response = client.get("/api/notes")

    assert response.status_code == 200
    assert response.get_json() == rows

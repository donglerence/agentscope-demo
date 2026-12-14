"""Tests for the Snake mini-game FastAPI server."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from snake_game.server import create_app


def make_client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "test_scores.db")
    return TestClient(app)


def test_frontend_and_health(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}

    page = client.get("/")
    assert page.status_code == 200
    assert "Snake Arena" in page.text

    js = client.get("/static/game.js")
    assert js.status_code == 200
    assert 'type="module"' in page.text
    for module in ("engine", "renderer"):
        assert f"./{module}.js" in js.text
        assert client.get(f"/static/{module}.js").status_code == 200


def test_submit_scores_and_leaderboard_ranking(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    # First score sets a new best
    r1 = client.post(
        "/api/scores",
        json={
            "player_name": "Alice",
            "score": 120,
            "difficulty": "normal",
            "wall_mode": "classic",
            "food_eaten": 10,
            "duration_sec": 45,
        },
    )
    assert r1.status_code == 201
    data1 = r1.json()
    assert data1["rank"] == 1
    assert data1["is_new_best"] is True

    # Higher score takes rank 1
    r2 = client.post(
        "/api/scores",
        json={
            "player_name": "Bob",
            "score": 200,
            "difficulty": "normal",
            "wall_mode": "wrap",
            "food_eaten": 16,
            "duration_sec": 60,
        },
    )
    assert r2.status_code == 201
    assert r2.json()["rank"] == 1
    assert r2.json()["is_new_best"] is True

    # Same score as Alice but faster duration ranks ahead of Alice
    r3 = client.post(
        "/api/scores",
        json={
            "player_name": "Charlie",
            "score": 120,
            "difficulty": "normal",
            "wall_mode": "classic",
            "food_eaten": 10,
            "duration_sec": 30,
        },
    )
    assert r3.status_code == 201
    assert r3.json()["rank"] == 2
    assert r3.json()["is_new_best"] is False

    # Different difficulty score
    r4 = client.post(
        "/api/scores",
        json={
            "player_name": "Diana",
            "score": 80,
            "difficulty": "hard",
            "wall_mode": "classic",
            "food_eaten": 8,
            "duration_sec": 25,
        },
    )
    assert r4.status_code == 201
    assert r4.json()["rank"] == 1

    # Query normal leaderboard
    lb_normal = client.get("/api/leaderboard?difficulty=normal&limit=10").json()
    assert [row["player_name"] for row in lb_normal] == ["Bob", "Charlie", "Alice"]

    # Query all leaderboard
    lb_all = client.get("/api/leaderboard?difficulty=all&limit=10").json()
    assert [row["player_name"] for row in lb_all] == ["Bob", "Charlie", "Alice", "Diana"]

    # Check global stats
    stats = client.get("/api/stats").json()
    assert stats["total_games"] == 4
    assert stats["highest_score"] == 200
    assert stats["average_score"] == 130.0
    assert stats["total_food_eaten"] == 44


def test_invalid_score_payload_rejected(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    res_blank = client.post(
        "/api/scores",
        json={"player_name": "   ", "score": 50, "difficulty": "normal"},
    )
    assert res_blank.status_code == 422

    res_neg = client.post(
        "/api/scores",
        json={"player_name": "Player", "score": -10, "difficulty": "normal"},
    )
    assert res_neg.status_code == 422


def test_food_and_score_consistency(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    for count, score in [(5, 70), (6, 50), (6, 65), (398, 3980)]:
        payload = {"player_name": "Player", "food_eaten": count, "score": score}
        assert client.post("/api/scores", json=payload).status_code == 422
    payload = {"player_name": "Player", "food_eaten": 6, "score": 80}
    assert client.post("/api/scores", json=payload).status_code == 201


def test_impossible_duration_rejected(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    base = {"player_name": "Player", "food_eaten": 100, "score": 1000}
    # normal: 100 foods * 68 ms = 6.8 s at the very least -> 6 s
    for difficulty, too_fast, ok in [("easy", 8, 9), ("normal", 5, 6), ("hard", 4, 5)]:
        bad = {**base, "difficulty": difficulty, "duration_sec": too_fast}
        assert client.post("/api/scores", json=bad).status_code == 422
        good = {**base, "difficulty": difficulty, "duration_sec": ok}
        assert client.post("/api/scores", json=good).status_code == 201


def test_omitted_food_cannot_bypass_limits(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    # Above theoretical max score (5290) or non-multiple of 10
    assert client.post("/api/scores", json={"player_name": "Hacker", "score": 5300, "duration_sec": 300}).status_code == 422
    assert client.post("/api/scores", json={"player_name": "Hacker", "score": 15, "duration_sec": 10}).status_code == 422

    # Omitting food_eaten still enforces minimum duration derived from score (800 pts >= 60 foods -> >= 4s on normal)
    assert client.post("/api/scores", json={"player_name": "Hacker", "score": 800, "duration_sec": 0}).status_code == 422
    assert client.post("/api/scores", json={"player_name": "Legacy", "score": 800, "duration_sec": 4}).status_code == 201
    assert client.post("/api/scores", json={"player_name": "Champ", "score": 5290, "duration_sec": 30}).status_code == 201

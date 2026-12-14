"""FastAPI backend server for the Snake mini-game."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DB_PATH = BASE_DIR / "scores.db"

Difficulty = Literal["easy", "normal", "hard"]
WallMode = Literal["classic", "wrap"]

# Fastest move interval per difficulty; keep in sync with static/engine.js.
MIN_MOVE_MS: dict[str, int] = {"easy": 95, "normal": 68, "hard": 50}
MAX_FOOD = 397
# 20x20 grid minus initial 3 segments -> at most 397 foods (331 normal + 66 bonus).
MAX_SCORE = MAX_FOOD * 10 + (MAX_FOOD // 6) * 20


def get_db_path() -> Path:
    env_path = os.environ.get("SNAKE_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with get_db(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_name TEXT NOT NULL,
                score INTEGER NOT NULL,
                difficulty TEXT NOT NULL,
                wall_mode TEXT NOT NULL DEFAULT 'classic',
                food_eaten INTEGER NOT NULL DEFAULT 0,
                duration_sec INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_scores_rank
            ON scores (difficulty, score DESC, duration_sec ASC, id ASC)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_scores_global
            ON scores (score DESC, duration_sec ASC, id ASC)
            """
        )


class ScoreSubmit(BaseModel):
    player_name: str = Field(..., min_length=1, max_length=20)
    score: int = Field(..., ge=0, le=MAX_SCORE)
    difficulty: Difficulty = "normal"
    wall_mode: WallMode = "classic"
    food_eaten: int = Field(0, ge=0, le=MAX_FOOD)
    duration_sec: int = Field(0, ge=0, le=86400)

    @field_validator("player_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("玩家昵称不能为空")
        return cleaned

    @model_validator(mode="after")
    def check_score(self) -> ScoreSubmit:
        if self.score % 10 != 0:
            raise ValueError("得分必须是 10 的倍数")
        # Older clients may omit food_eaten; derive the minimum possible food count from score.
        if "food_eaten" in self.model_fields_set:
            # Each bonus replaces a 10-point fruit and needs five normal fruits.
            extra = self.score - 10 * self.food_eaten
            if extra < 0 or extra % 20 or extra // 20 > self.food_eaten // 6:
                raise ValueError("得分与食物数量不一致")
            effective_food = self.food_eaten
        else:
            groups, rem = divmod(self.score, 80)
            effective_food = groups * 6 + min(6, (rem + 9) // 10)
        # Each food needs at least one move, and no move is faster than minMs.
        min_duration = effective_food * MIN_MOVE_MS[self.difficulty] // 1000
        if self.duration_sec < min_duration:
            raise ValueError("用时与食物数量不匹配")
        return self


class ScoreRecord(BaseModel):
    id: int
    player_name: str
    score: int
    difficulty: Difficulty
    wall_mode: WallMode
    food_eaten: int
    duration_sec: int
    created_at: str


class ScoreSubmitResponse(BaseModel):
    record: ScoreRecord
    rank: int
    is_new_best: bool


class StatsResponse(BaseModel):
    total_games: int
    highest_score: int
    average_score: float
    total_food_eaten: int


def create_app(db_path: Path | None = None) -> FastAPI:
    app = FastAPI(title="Snake Mini-Game Server", version="1.0.0")
    resolved_db = db_path

    def current_db() -> Path:
        return resolved_db or get_db_path()

    init_db(current_db())

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        index_file = STATIC_DIR / "index.html"
        if not index_file.exists():
            raise HTTPException(status_code=404, detail="Frontend assets not found")
        return FileResponse(str(index_file))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/leaderboard", response_model=list[ScoreRecord])
    def get_leaderboard(
        difficulty: Literal["all", "easy", "normal", "hard"] = Query("all"),
        limit: int = Query(10, ge=1, le=50),
    ) -> list[ScoreRecord]:
        with get_db(current_db()) as conn:
            if difficulty == "all":
                rows = conn.execute(
                    """
                    SELECT id, player_name, score, difficulty, wall_mode,
                           food_eaten, duration_sec, created_at
                    FROM scores
                    ORDER BY score DESC, duration_sec ASC, id ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, player_name, score, difficulty, wall_mode,
                           food_eaten, duration_sec, created_at
                    FROM scores
                    WHERE difficulty = ?
                    ORDER BY score DESC, duration_sec ASC, id ASC
                    LIMIT ?
                    """,
                    (difficulty, limit),
                ).fetchall()
        return [ScoreRecord(**dict(row)) for row in rows]

    @app.post("/api/scores", response_model=ScoreSubmitResponse, status_code=201)
    def submit_score(payload: ScoreSubmit) -> ScoreSubmitResponse:
        created_at = datetime.now(timezone.utc).isoformat()
        with get_db(current_db()) as conn:
            prev_best_row = conn.execute(
                "SELECT MAX(score) AS best FROM scores WHERE difficulty = ?",
                (payload.difficulty,),
            ).fetchone()
            prev_best = prev_best_row["best"] if prev_best_row and prev_best_row["best"] is not None else -1

            cursor = conn.execute(
                """
                INSERT INTO scores (
                    player_name, score, difficulty, wall_mode,
                    food_eaten, duration_sec, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.player_name,
                    payload.score,
                    payload.difficulty,
                    payload.wall_mode,
                    payload.food_eaten,
                    payload.duration_sec,
                    created_at,
                ),
            )
            record_id = int(cursor.lastrowid)

            rank_row = conn.execute(
                """
                SELECT COUNT(*) + 1 AS rank
                FROM scores
                WHERE difficulty = ?
                  AND (
                    score > ?
                    OR (score = ? AND duration_sec < ?)
                    OR (score = ? AND duration_sec = ? AND id < ?)
                  )
                """,
                (
                    payload.difficulty,
                    payload.score,
                    payload.score,
                    payload.duration_sec,
                    payload.score,
                    payload.duration_sec,
                    record_id,
                ),
            ).fetchone()
            rank = int(rank_row["rank"])

        record = ScoreRecord(
            id=record_id,
            player_name=payload.player_name,
            score=payload.score,
            difficulty=payload.difficulty,
            wall_mode=payload.wall_mode,
            food_eaten=payload.food_eaten,
            duration_sec=payload.duration_sec,
            created_at=created_at,
        )
        return ScoreSubmitResponse(
            record=record,
            rank=rank,
            is_new_best=payload.score > prev_best and payload.score > 0,
        )

    @app.get("/api/stats", response_model=StatsResponse)
    def get_stats() -> StatsResponse:
        with get_db(current_db()) as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_games,
                    COALESCE(MAX(score), 0) AS highest_score,
                    COALESCE(AVG(score), 0.0) AS average_score,
                    COALESCE(SUM(food_eaten), 0) AS total_food_eaten
                FROM scores
                """
            ).fetchone()
        return StatsResponse(
            total_games=int(row["total_games"]),
            highest_score=int(row["highest_score"]),
            average_score=round(float(row["average_score"]), 1),
            total_food_eaten=int(row["total_food_eaten"]),
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("SNAKE_HOST", "127.0.0.1")
    port = int(os.environ.get("SNAKE_PORT", "8000"))
    uvicorn.run(app, host=host, port=port, reload=False)

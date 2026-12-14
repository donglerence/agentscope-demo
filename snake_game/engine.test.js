import test from "node:test";
import assert from "node:assert/strict";
import { SnakeGame, GRID_SIZE } from "./static/engine.js";

function running(mode = "classic") {
  const game = new SnakeGame("normal", mode);
  game.state = "running";
  game.food = { x: 0, y: 0 };
  return game;
}

for (const hz of [60, 120, 144]) {
  test(`${hz} Hz: ten seconds produce 83 moves at 120 ms per move`, () => {
    const game = running("wrap");
    let previous = 0;
    for (let frame = 1; frame <= 10 * hz; frame++) {
      const now = frame * 1000 / hz;
      game.advance(now - previous);
      previous = now;
    }
    assert.equal(game.elapsedSec, 10);
    assert.equal(game.nextMoveMs, 84 * 120);
    assert.equal(game.snake[0].x, 13);
  });
}

test("reject reversals and buffer two perpendicular turns", () => {
  const game = running();
  for (const key of ["LEFT", "UP", "DOWN", "LEFT", "UP"]) game.queueDirection(key);
  game.advance(240);
  assert.deepEqual(game.snake[0], { x: 9, y: 9 });
  assert.equal(game.inputQueue.length, 0);
});

test("wall collision ends classic play but wraps in wrap mode", () => {
  for (const mode of ["classic", "wrap"]) {
    const game = running(mode);
    for (let i = 0; i < 10; i++) game.advance(120);
    assert.equal(game.state, mode === "classic" ? "gameover" : "running");
    assert.equal(game.snake[0].x, mode === "classic" ? 19 : 0);
  }
});

test("only the departing tail can be entered", () => {
  for (const longer of [false, true]) {
    const game = running();
    game.snake = [{ x: 1, y: 1 }, { x: 1, y: 2 }, { x: 2, y: 2 }, { x: 2, y: 1 }];
    if (longer) game.snake.push({ x: 2, y: 0 });
    game.advance(120);
    assert.equal(game.state, longer ? "gameover" : "running");
  }
});

test("paused time is excluded and expiry precedes collision", () => {
  const game = running();
  game.bonusFood = { x: 11, y: 10, expiresAt: 120 };
  game.advance(70);
  game.state = "paused";
  game.advance(8000);
  assert.equal(game.elapsedMs, 70);
  assert.ok(game.bonusFood);
  game.state = "running";
  game.advance(50);
  assert.equal(game.bonusFood, null);
  assert.equal(game.score, 0);
  assert.equal(game.snake.length, 3);
});

test("only normal food advances the five-fruit bonus cycle", () => {
  const game = running("wrap");
  function eatNormal() {
    game.food = { x: (game.snake[0].x + 1) % GRID_SIZE, y: 10 };
    game.advance(game.nextMoveMs - game.elapsedMs);
  }
  for (let i = 0; i < 5; i++) eatNormal();
  assert.equal(game.bonusFood.expiresAt, game.elapsedMs + 7000);
  game.food = { x: 0, y: 0 };
  game.bonusFood.x = 16;
  game.bonusFood.y = 10;
  game.advance(game.intervalMs);
  assert.equal(game.score, 80);
  for (let i = 0; i < 4; i++) eatNormal();
  assert.equal(game.bonusFood, null);
  eatNormal();
  assert.ok(game.bonusFood);
  assert.equal(game.foodEaten, 11);
});

test("a bonus in the last free cell becomes normal food before victory", () => {
  const game = running();
  game.snake = [];
  for (let y = 0; y < GRID_SIZE; y++) {
    for (let i = 0; i < GRID_SIZE; i++) {
      const x = y % 2 ? GRID_SIZE - 1 - i : i;
      game.snake.unshift({ x, y });
    }
  }
  game.bonusFood = { ...game.snake.shift(), expiresAt: 7000 };
  game.food = game.snake.shift();
  game.direction = { x: -1, y: 0 };
  game.normalCount = game.snake.length - 3;
  game.advance(game.nextMoveMs);
  assert.equal(game.state, "running");
  assert.equal(game.bonusFood, null);
  assert.deepEqual(game.food, { x: 0, y: 19 });
  game.advance(game.intervalMs);
  assert.equal(game.state, "won");
  assert.equal(game.snake.length, 400);
  assert.equal(game.score, 3970);
});

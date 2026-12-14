export const GRID_SIZE = 20;
export const DIFFICULTY_CONFIG = {
  easy: { baseMs: 155, minMs: 95, stepMs: 2, label: "简单" },
  normal: { baseMs: 120, minMs: 68, stepMs: 3, label: "普通" },
  hard: { baseMs: 88, minMs: 50, stepMs: 3, label: "困难" },
};

const DIRS = {
  UP: { x: 0, y: -1 },
  DOWN: { x: 0, y: 1 },
  LEFT: { x: -1, y: 0 },
  RIGHT: { x: 1, y: 0 },
};

const cellId = ({ x, y }) => y * GRID_SIZE + x;
const matches = (cell, x, y) => cell && cell.x === x && cell.y === y;

export class SnakeGame {
  constructor(difficulty = "normal", wallMode = "classic") {
    this.config = Object.freeze({ difficulty, wallMode });
    const mid = Math.floor(GRID_SIZE / 2);
    this.snake = [0, 1, 2].map(offset => ({ x: mid - offset, y: mid }));
    this.direction = DIRS.RIGHT;
    this.inputQueue = [];
    this.normalCount = 0;
    this.bonusCount = 0;
    this.bonusFood = null;
    this.food = this.randomFreeCell();
    this.state = "ready";
    this.elapsedMs = 0;
    this.nextMoveMs = this.intervalMs;
  }

  get foodEaten() {
    return this.normalCount + this.bonusCount;
  }

  get score() {
    return this.normalCount * 10 + this.bonusCount * 30;
  }

  get elapsedSec() {
    return Math.floor(this.elapsedMs / 1000);
  }

  get intervalMs() {
    const cfg = DIFFICULTY_CONFIG[this.config.difficulty];
    return Math.max(cfg.minMs, cfg.baseMs - this.foodEaten * cfg.stepMs);
  }

  randomFreeCell() {
    const occupied = new Set(this.snake.map(cellId));
    if (this.food) occupied.add(cellId(this.food));
    if (this.bonusFood) occupied.add(cellId(this.bonusFood));
    const free = [];
    for (let i = 0; i < GRID_SIZE * GRID_SIZE; i++) {
      if (!occupied.has(i)) free.push(i);
    }
    if (!free.length) return null;
    const id = free[Math.floor(Math.random() * free.length)];
    return { x: id % GRID_SIZE, y: Math.floor(id / GRID_SIZE) };
  }

  queueDirection(key) {
    const next = DIRS[key];
    if (!next || this.state !== "running" || this.inputQueue.length >= 2) return;
    const previous = this.inputQueue.at(-1) || this.direction;
    // Only perpendicular turns are valid.
    if (previous.x * next.x + previous.y * next.y === 0) this.inputQueue.push(next);
  }

  advance(deltaMs) {
    const events = [];
    if (this.state !== "running") return events;
    this.elapsedMs += deltaMs;
    // Keep fractional frame time, but limit catch-up after a long stall.
    this.nextMoveMs = Math.max(this.nextMoveMs, this.elapsedMs - 250);
    while (this.nextMoveMs <= this.elapsedMs && this.state === "running") {
      this.expireBonus(this.nextMoveMs);
      const event = this.step(this.nextMoveMs);
      if (event) events.push(event);
      if (this.state !== "running") this.elapsedMs = this.nextMoveMs;
      this.nextMoveMs += this.intervalMs;
    }
    this.expireBonus(this.elapsedMs);
    return events;
  }

  expireBonus(now) {
    if (this.bonusFood && now >= this.bonusFood.expiresAt) this.bonusFood = null;
  }

  step(now) {
    if (this.inputQueue.length) this.direction = this.inputQueue.shift();
    const head = this.snake[0];
    let x = head.x + this.direction.x;
    let y = head.y + this.direction.y;
    if (this.config.wallMode === "wrap") {
      x = (x + GRID_SIZE) % GRID_SIZE;
      y = (y + GRID_SIZE) % GRID_SIZE;
    } else if (x < 0 || x >= GRID_SIZE || y < 0 || y >= GRID_SIZE) {
      this.state = "gameover";
      return;
    }

    const normal = matches(this.food, x, y);
    const bonus = matches(this.bonusFood, x, y);
    // The tail vacates its cell on the same move unless the snake grows.
    const limit = this.snake.length - (normal || bonus ? 0 : 1);
    for (let i = 0; i < limit; i++) {
      if (matches(this.snake[i], x, y)) {
        this.state = "gameover";
        return;
      }
    }
    this.snake.unshift({ x, y });
    if (!normal && !bonus) {
      this.snake.pop();
      return;
    }

    if (bonus) {
      this.bonusCount++;
      this.bonusFood = null;
    } else {
      this.normalCount++;
      this.food = this.randomFreeCell();
      if (this.snake.length === GRID_SIZE * GRID_SIZE) {
        this.state = "won";
      } else if (!this.food) {
        // The bonus occupies the last free cell. Keep it playable indefinitely.
        this.food = { x: this.bonusFood.x, y: this.bonusFood.y };
        this.bonusFood = null;
      } else if (this.normalCount % 5 === 0 && !this.bonusFood) {
        const pos = this.randomFreeCell();
        const duration = 7000;
        if (pos) this.bonusFood = { ...pos, expiresAt: now + duration, duration };
      }
    }
    return { x, y, bonus: Boolean(bonus) };
  }
}

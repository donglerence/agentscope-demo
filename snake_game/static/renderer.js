import { GRID_SIZE } from "./engine.js";

const canvas = document.getElementById("game-canvas");
const ctx = canvas.getContext("2d");
const grid = document.createElement("canvas");
let particles = [];
let boardPixelSize;

export function resize() {
  const rect = canvas.parentElement.getBoundingClientRect();
  const size = Math.max(260, Math.floor(rect.width));
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.floor(size * dpr);
  canvas.height = Math.floor(size * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  boardPixelSize = size;
  grid.width = canvas.width;
  grid.height = canvas.height;
  const bg = grid.getContext("2d");
  bg.setTransform(dpr, 0, 0, dpr, 0, 0);
  const cell = size / GRID_SIZE;

  // Background
  bg.fillStyle = "#0a1016";
  bg.fillRect(0, 0, size, size);

  // Subtle grid
  bg.strokeStyle = "rgba(255, 255, 255, 0.035)";
  bg.lineWidth = 1;
  for (let i = 1; i < GRID_SIZE; i++) {
    const p = Math.round(i * cell) + 0.5;
    bg.beginPath();
    bg.moveTo(p, 0);
    bg.lineTo(p, size);
    bg.stroke();

    bg.beginPath();
    bg.moveTo(0, p);
    bg.lineTo(size, p);
    bg.stroke();
  }
}

export function clearParticles() {
  particles = [];
}

export function spawnParticles(gridX, gridY, color, bornAt) {
  const cell = boardPixelSize / GRID_SIZE;
  const cx = (gridX + 0.5) * cell;
  const cy = (gridY + 0.5) * cell;
  for (let i = 0; i < 12; i++) {
    const angle = (Math.PI * 2 * i) / 12 + Math.random() * 0.4;
    const speed = 1.4 + Math.random() * 2.4;
    particles.push({
      x: cx,
      y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      bornAt,
      color,
    });
  }
}
function drawRoundedRect(x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
  ctx.fill();
}

export function render(game) {
  const { snake, direction, food, bonusFood, elapsedMs: now } = game;
  const cell = boardPixelSize / GRID_SIZE;
  ctx.drawImage(grid, 0, 0, boardPixelSize, boardPixelSize);

  // Normal food (pulsing coral/red orb)
  if (food) {
    const pulse = 0.85 + 0.15 * Math.sin(now / 180);
    const cx = (food.x + 0.5) * cell;
    const cy = (food.y + 0.5) * cell;
    const r = cell * 0.36 * pulse;

    ctx.save();
    ctx.shadowColor = "#fb7185";
    ctx.shadowBlur = 14;
    ctx.fillStyle = "#fb7185";
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // Golden bonus food with countdown arc
  if (bonusFood) {
    const remaining = Math.max(0, bonusFood.expiresAt - now);
    const ratio = remaining / bonusFood.duration;
    const cx = (bonusFood.x + 0.5) * cell;
    const cy = (bonusFood.y + 0.5) * cell;

    ctx.save();
    ctx.shadowColor = "#fbbf24";
    ctx.shadowBlur = 16;
    ctx.fillStyle = "#fbbf24";
    ctx.beginPath();
    ctx.arc(cx, cy, cell * 0.34, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = "rgba(251, 191, 36, 0.85)";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.arc(cx, cy, cell * 0.45, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * ratio);
    ctx.stroke();
    ctx.restore();
  }

  // Snake body (draw tail to head)
  for (let i = snake.length - 1; i >= 0; i--) {
    const seg = snake[i];
    const pad = i === 0 ? 1.5 : 2.2;
    const x = seg.x * cell + pad;
    const y = seg.y * cell + pad;
    const w = cell - pad * 2;
    const h = cell - pad * 2;
    const ratio = i / Math.max(1, snake.length - 1);

    if (i === 0) {
      ctx.save();
      ctx.shadowColor = "rgba(46, 229, 157, 0.45)";
      ctx.shadowBlur = 10;
      ctx.fillStyle = "#34f5a8";
      drawRoundedRect(x, y, w, h, Math.min(7, w * 0.32));
      ctx.restore();

      // Eyes
      const eyeSize = Math.max(2.2, cell * 0.11);
      const cx = seg.x * cell + cell / 2;
      const cy = seg.y * cell + cell / 2;
      const forward = cell * 0.18;
      const side = cell * 0.18;

      const ex1 = cx + direction.x * forward - direction.y * side;
      const ey1 = cy + direction.y * forward + direction.x * side;
      const ex2 = cx + direction.x * forward + direction.y * side;
      const ey2 = cy + direction.y * forward - direction.x * side;

      ctx.fillStyle = "#062115";
      ctx.beginPath();
      ctx.arc(ex1, ey1, eyeSize, 0, Math.PI * 2);
      ctx.arc(ex2, ey2, eyeSize, 0, Math.PI * 2);
      ctx.fill();
    } else {
      const g = Math.round(215 - ratio * 85);
      const b = Math.round(145 - ratio * 45);
      ctx.fillStyle = `rgb(25, ${g}, ${b})`;
      drawRoundedRect(x, y, w, h, Math.min(6, w * 0.28));
    }
  }

  // Particles
  for (let i = particles.length - 1; i >= 0; i--) {
    const p = particles[i];
    const age = (now - p.bornAt) * 60 / 1000;
    const life = 1 - age * 0.04;
    if (life <= 0) {
      particles.splice(i, 1);
      continue;
    }
    ctx.save();
    ctx.globalAlpha = life;
    ctx.fillStyle = p.color;
    ctx.beginPath();
    ctx.arc(p.x + age * p.vx, p.y + age * p.vy, 2.8 * life, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
}

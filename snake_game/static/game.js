import { SnakeGame, DIFFICULTY_CONFIG } from "./engine.js";
import { resize, render, spawnParticles, clearParticles } from "./renderer.js";

const WALL_LABELS = { classic: "撞墙", wrap: "穿墙" };
const scoreEl = document.getElementById("score");
const bestScoreEl = document.getElementById("best-score");
const lengthEl = document.getElementById("snake-length");
const elapsedEl = document.getElementById("elapsed-time");
const difficultySelect = document.getElementById("difficulty-select");
const wallModeSelect = document.getElementById("wall-mode-select");
const btnStart = document.getElementById("btn-start");
const btnPause = document.getElementById("btn-pause");
const btnSound = document.getElementById("btn-sound");
const serverStatusEl = document.getElementById("server-status");

const overlay = document.getElementById("game-overlay");
const overlayReady = document.getElementById("overlay-ready");
const overlayPaused = document.getElementById("overlay-paused");
const overlayGameOver = document.getElementById("overlay-gameover");
const btnOverlayStart = document.getElementById("btn-overlay-start");
const btnOverlayResume = document.getElementById("btn-overlay-resume");
const btnOverlayRestart = document.getElementById("btn-overlay-restart");

const finalScoreEl = document.getElementById("final-score");
const gameoverMetaEl = document.getElementById("gameover-meta");
const newRecordBadge = document.getElementById("new-record-badge");
const scoreForm = document.getElementById("score-form");
const playerNameInput = document.getElementById("player-name");
const btnSubmitScore = document.getElementById("btn-submit-score");
const submitFeedbackEl = document.getElementById("submit-feedback");

const leaderboardList = document.getElementById("leaderboard-list");
const leaderboardTabs = document.getElementById("leaderboard-tabs");
const btnRefreshBoard = document.getElementById("btn-refresh-board");

const statTotalGames = document.getElementById("stat-total-games");
const statHighestScore = document.getElementById("stat-highest-score");
const statAvgScore = document.getElementById("stat-avg-score");
const statTotalFood = document.getElementById("stat-total-food");

// Audio synthesizer (zero external assets)
let audioCtx = null;
let soundEnabled = true;

function playTone(freq, duration, type = "sine", gainVal = 0.08) {
  if (!soundEnabled) return;
  try {
    if (!audioCtx) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AudioContextClass();
    }
    if (audioCtx.state === "suspended") audioCtx.resume();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, audioCtx.currentTime);
    gain.gain.setValueAtTime(gainVal, audioCtx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + duration);
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start();
    osc.stop(audioCtx.currentTime + duration);
  } catch {
    // Ignore audio errors when autoplay is restricted
  }
}

function soundEat() {
  playTone(540, 0.08, "triangle", 0.09);
  setTimeout(() => playTone(740, 0.09, "triangle", 0.07), 50);
}

function soundBonus() {
  playTone(660, 0.08, "sine", 0.1);
  setTimeout(() => playTone(880, 0.09, "sine", 0.09), 60);
  setTimeout(() => playTone(1174, 0.14, "sine", 0.09), 120);
}

function soundGameOver() {
  playTone(300, 0.14, "sawtooth", 0.08);
  setTimeout(() => playTone(210, 0.22, "sawtooth", 0.08), 110);
}

let game = new SnakeGame();
let lastFrameTime = 0;
let animFrameId = null;
let activeLeaderboardDiff = "all";
let scoreSubmitted = false;

let localBest = Number(localStorage.getItem("snake_local_best") || "0");
bestScoreEl.textContent = String(localBest);

const savedName = localStorage.getItem("snake_player_name");
if (savedName) {
  playerNameInput.value = savedName;
}

function redraw() {
  resize();
  render(game);
}
window.addEventListener("resize", redraw);

function formatTime(totalSec) {
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function updateHUD() {
  const { score, snake, elapsedSec } = game;
  scoreEl.textContent = String(score);
  lengthEl.textContent = String(snake.length);
  elapsedEl.textContent = formatTime(elapsedSec);
  if (score > localBest) {
    localBest = score;
    localStorage.setItem("snake_local_best", String(localBest));
    bestScoreEl.textContent = String(localBest);
  }
}

function showOverlay(mode) {
  overlayReady.classList.add("hidden");
  overlayPaused.classList.add("hidden");
  overlayGameOver.classList.add("hidden");

  if (mode === "none") {
    overlay.classList.add("hidden");
    return;
  }

  overlay.classList.remove("hidden");
  if (mode === "ready") overlayReady.classList.remove("hidden");
  if (mode === "paused") overlayPaused.classList.remove("hidden");
  if (mode === "gameover") overlayGameOver.classList.remove("hidden");
}

function resume() {
  game.state = "running";
  lastFrameTime = performance.now();
  btnPause.textContent = "暂停";
  showOverlay("none");
  animFrameId = requestAnimationFrame(loop);
}

function startGame() {
  cancelAnimationFrame(animFrameId);
  game = new SnakeGame(difficultySelect.value, wallModeSelect.value);
  clearParticles();
  scoreSubmitted = false;
  updateHUD();
  difficultySelect.disabled = true;
  wallModeSelect.disabled = true;
  btnStart.textContent = "重新开始";
  btnPause.disabled = false;
  resume();
}

function togglePause() {
  if (game.state === "running") {
    cancelAnimationFrame(animFrameId);
    game.state = "paused";
    btnPause.textContent = "继续";
    showOverlay("paused");
  } else if (game.state === "paused") {
    resume();
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden && game.state === "running") togglePause();
});

function finishGame() {
  const { score, foodEaten, elapsedSec, state } = game;
  document.getElementById("result-title").textContent =
    state === "won" ? "恭喜通关！" : "游戏结束";
  if (state === "won") soundBonus();
  else soundGameOver();
  difficultySelect.disabled = false;
  wallModeSelect.disabled = false;
  btnPause.disabled = true;

  finalScoreEl.textContent = String(score);
  gameoverMetaEl.textContent = `吃了 ${foodEaten} 个食物 · 用时 ${elapsedSec} 秒`;
  newRecordBadge.classList.remove("show");
  submitFeedbackEl.textContent = "";
  submitFeedbackEl.classList.remove("error");
  btnSubmitScore.disabled = false;
  btnSubmitScore.textContent = "提交成绩";
  showOverlay("gameover");
}

function loop(now) {
  const previousSec = game.elapsedSec;
  const events = game.advance(Math.max(0, now - lastFrameTime));
  lastFrameTime = Math.max(now, lastFrameTime);
  for (const { x, y, bonus } of events) {
    if (game.state !== "won") {
      if (bonus) soundBonus();
      else soundEat();
    }
    spawnParticles(x, y, bonus ? "#fbbf24" : "#2ee59d", game.elapsedMs);
  }
  if (events.length || previousSec !== game.elapsedSec) updateHUD();
  render(game);
  if (game.state === "running") animFrameId = requestAnimationFrame(loop);
  else finishGame();
}

// Keyboard & touch events
window.addEventListener("keydown", (e) => {
  if (document.activeElement === playerNameInput) {
    if (e.code === "Escape") playerNameInput.blur();
    return;
  }

  const keyMap = {
    ArrowUp: "UP",
    KeyW: "UP",
    ArrowDown: "DOWN",
    KeyS: "DOWN",
    ArrowLeft: "LEFT",
    KeyA: "LEFT",
    ArrowRight: "RIGHT",
    KeyD: "RIGHT",
  };

  if (keyMap[e.code]) {
    e.preventDefault();
    if (game.state === "ready") startGame();
    if (game.state === "running") game.queueDirection(keyMap[e.code]);
    return;
  }

  if (e.repeat && (e.code === "Space" || e.code === "KeyR")) return;
  if (e.code === "Space") {
    e.preventDefault();
    if (game.state === "running" || game.state === "paused") {
      togglePause();
    } else if (game.state === "ready") {
      startGame();
    }
    return;
  }

  if (e.code === "KeyR" && (game.state === "running" || game.state === "paused" || game.state === "gameover" || game.state === "won")) {
    e.preventDefault();
    startGame();
  }
});

document.querySelectorAll(".dpad-btn").forEach((btn) => {
  btn.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const dir = btn.getAttribute("data-dir");
    if (game.state === "ready") startGame();
    if (game.state === "running") game.queueDirection(dir);
  });
});

btnStart.addEventListener("click", startGame);
btnOverlayStart.addEventListener("click", startGame);
btnOverlayRestart.addEventListener("click", startGame);
btnPause.addEventListener("click", togglePause);
btnOverlayResume.addEventListener("click", togglePause);

btnSound.addEventListener("click", () => {
  soundEnabled = !soundEnabled;
  btnSound.textContent = soundEnabled ? "🔊" : "🔇";
});

// Backend API integration
async function checkServerHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error("Unhealthy");
    serverStatusEl.className = "server-pill online";
    serverStatusEl.querySelector("span:last-child").textContent = "后端服务在线";
  } catch {
    serverStatusEl.className = "server-pill offline";
    serverStatusEl.querySelector("span:last-child").textContent = "后端未连接";
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function extractErrorMessage(err) {
  const detail = err?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const msg = detail[0]?.msg;
    if (typeof msg === "string" && msg) {
      return msg.replace(/^Value error,\s*/i, "");
    }
  }
  return "提交失败";
}

let boardRequest = 0;

async function fetchLeaderboard(diff = activeLeaderboardDiff) {
  const request = ++boardRequest;
  try {
    const res = await fetch(`/api/leaderboard?difficulty=${encodeURIComponent(diff)}&limit=10`);
    if (!res.ok) throw new Error("Failed");
    const items = await res.json();

    if (request !== boardRequest) return;
    if (!items.length) {
      leaderboardList.innerHTML = `<div class="empty-state">暂无记录，快来拿下第一名！</div>`;
      return;
    }

    leaderboardList.innerHTML = items
      .map((item, idx) => {
        const rank = idx + 1;
        const topClass = rank <= 3 ? `top-${rank}` : "";
        const medal = rank === 1 ? "🥇" : rank === 2 ? "🥈" : rank === 3 ? "🥉" : `#${rank}`;
        const diffLabel = DIFFICULTY_CONFIG[item.difficulty]?.label || item.difficulty;
        const wallLabel = WALL_LABELS[item.wall_mode] || item.wall_mode;
        return `
          <div class="lb-item ${topClass}">
            <div class="lb-rank">${medal}</div>
            <div class="lb-player">
              <div class="lb-name">${escapeHtml(item.player_name)}</div>
              <div class="lb-meta">${diffLabel} · ${wallLabel} · ${item.duration_sec}s</div>
            </div>
            <div class="lb-score">${item.score}</div>
          </div>
        `;
      })
      .join("");
  } catch {
    if (request !== boardRequest) return;
    leaderboardList.innerHTML = `<div class="empty-state">无法加载排行榜</div>`;
  }
}

async function fetchStats() {
  try {
    const res = await fetch("/api/stats");
    if (!res.ok) throw new Error("Failed");
    const data = await res.json();
    statTotalGames.textContent = String(data.total_games);
    statHighestScore.textContent = String(data.highest_score);
    statAvgScore.textContent = String(data.average_score);
    statTotalFood.textContent = String(data.total_food_eaten);
  } catch {
    // Ignore stats error
  }
}

scoreForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!["gameover", "won"].includes(game.state) || scoreSubmitted || btnSubmitScore.disabled) return;
  const round = game;
  const { score, foodEaten, elapsedSec, config } = round;

  const name = playerNameInput.value.trim();
  if (!name) return;

  localStorage.setItem("snake_player_name", name);
  btnSubmitScore.disabled = true;
  btnSubmitScore.textContent = "提交中...";
  submitFeedbackEl.textContent = "";
  submitFeedbackEl.classList.remove("error");

  try {
    const res = await fetch("/api/scores", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        player_name: name,
        score,
        difficulty: config.difficulty,
        wall_mode: config.wallMode,
        food_eaten: foodEaten,
        duration_sec: elapsedSec,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(err));
    }
    const result = await res.json();
    if (round !== game) return;
    scoreSubmitted = true;
    playerNameInput.blur();
    btnSubmitScore.textContent = "已上榜";
    if (result.is_new_best) {
      newRecordBadge.classList.add("show");
    }
    const diffLabel = DIFFICULTY_CONFIG[config.difficulty]?.label || "";
    submitFeedbackEl.textContent = `提交成功！当前在「${diffLabel}」榜排名第 ${result.rank} 名`;
    await Promise.all([fetchLeaderboard(), fetchStats()]);
  } catch (err) {
    if (round !== game) return;
    btnSubmitScore.disabled = false;
    btnSubmitScore.textContent = "提交成绩";
    submitFeedbackEl.classList.add("error");
    submitFeedbackEl.textContent = err.message || "网络错误，提交失败";
  }
});

leaderboardTabs.addEventListener("click", (e) => {
  const btn = e.target.closest(".tab");
  if (!btn) return;
  leaderboardTabs.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
  btn.classList.add("active");
  activeLeaderboardDiff = btn.getAttribute("data-diff");
  fetchLeaderboard(activeLeaderboardDiff);
});

btnRefreshBoard.addEventListener("click", () => {
  fetchLeaderboard();
  fetchStats();
});

// Initial draw & data fetch
updateHUD();
redraw();
showOverlay("ready");
checkServerHealth();
fetchLeaderboard();
fetchStats();

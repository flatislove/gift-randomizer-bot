import { useEffect, useRef, useState } from "react";
import "./styles.css";

interface GiftEntry {
  id: number;
  label: string;
  author: string;
}

interface GiftBoardState {
  botName: string;
  queue: GiftEntry[];
  drawn: GiftEntry[];
  queueLength: number;
  drawnCount: number;
}

function drawGiftChart(
  canvas: HTMLCanvasElement,
  queueLength: number,
  drawnCount: number
): void {
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    return;
  }

  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  canvas.width = width;
  canvas.height = height;

  ctx.clearRect(0, 0, width, height);

  const maxVal = Math.max(queueLength, drawnCount, 5);
  const bars = [
    { label: "В очереди", value: queueLength, color: "#38bdf8" },
    { label: "Разыграно", value: drawnCount, color: "#f472b6" }
  ];

  const barWidth = 96;
  const gap = 64;
  const baseY = height - 34;
  const maxBarHeight = height - 64;
  const startX = 48;

  bars.forEach((bar, index) => {
    const barHeight = Math.round((bar.value / maxVal) * maxBarHeight);
    const x = startX + index * (barWidth + gap);
    const y = baseY - barHeight;

    ctx.fillStyle = bar.color;
    ctx.fillRect(x, y, barWidth, barHeight);

    ctx.fillStyle = "#e2e8f0";
    ctx.font = "13px system-ui, sans-serif";
    ctx.fillText(String(bar.value), x + 40, y - 8);
    ctx.fillText(bar.label, x + 12, height - 12);
  });
}

export function App() {
  const [board, setBoard] = useState<GiftBoardState>({
    botName: "Gift Randomizer Bot",
    queue: [],
    drawn: [],
    queueLength: 0,
    drawnCount: 0
  });
  const [lastSync, setLastSync] = useState<string>("—");
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    let active = true;

    async function loadState(): Promise<void> {
      try {
        const response = await fetch("/api/state");
        if (!response.ok) {
          return;
        }
        const data = (await response.json()) as GiftBoardState;
        if (!active) {
          return;
        }
        setBoard(data);
        setLastSync(new Date().toLocaleTimeString());
      } catch {
        // Ошибки сети при опросе игнорируем до следующего тика
      }
    }

    loadState();
    const timer = window.setInterval(loadState, 2000);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (canvasRef.current) {
      drawGiftChart(canvasRef.current, board.queueLength, board.drawnCount);
    }
  }, [board.queueLength, board.drawnCount]);

  const equalChancePct =
    board.queueLength > 0 ? (100 / board.queueLength).toFixed(1) : "0.0";

  return (
    <main className="page">
      <header className="header">
        <h1 className="title">{board.botName}</h1>
        <span className="meta">
          Шанс в пуле: {equalChancePct}% · Синхронизация: {lastSync}
        </span>
      </header>

      <section className="panel">
        <h2 className="section-title">График очереди и розыгрышей</h2>
        <canvas ref={canvasRef} className="chart-canvas" />
      </section>

      <section className="panel">
        <h2 className="section-title">Очередь подарков ({board.queueLength})</h2>
        {board.queue.length === 0 ? (
          <p className="empty-state">
            Очередь пуста. Отправьте боту /join название подарка
          </p>
        ) : (
          <ul className="queue-list">
            {board.queue.map((item, position) => (
              <li key={item.id} className="queue-row">
                <div>
                  <span className="queue-badge">#{position + 1}</span>
                  <span>{item.label}</span>
                </div>
                <span className="queue-author">@{item.author}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}

export default App;

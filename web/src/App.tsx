import { useEffect, useRef, useState } from "react";
import "./styles.css";

interface ParticipantItem {
  telegramId: number;
  displayName: string;
  queueOrder: number;
  pickedCaseNumber: number | null;
  isOrganizer: boolean;
}

interface CaseItem {
  caseNumber: number;
  isOpened: boolean;
  hasPrize: boolean | null;
  prizeTitle: string | null;
  prizeDescription: string | null;
  openedByTelegramId: number | null;
}

interface RoomState {
  roomId: string;
  hostName: string;
  isOrganizer: boolean;
  isMember: boolean;
  maxParticipants: number;
  totalCases: number;
  status: "lobby" | "active" | "finished";
  currentTurnIndex: number;
  currentPlayer: ParticipantItem | null;
  canPick: boolean;
  participants: ParticipantItem[];
  cases: CaseItem[];
}

interface PrizeDraft {
  title: string;
  description: string;
}

interface InviteCredentials {
  roomCode: string;
  password: string;
}

declare global {
  interface Window {
    Telegram?: {
      WebApp?: {
        initData?: string;
        initDataUnsafe?: {
          start_param?: string;
        };
        ready?: () => void;
        expand?: () => void;
        setBackgroundColor?: (color: string) => void;
        setHeaderColor?: (color: string) => void;
        setBottomBarColor?: (color: string) => void;
      };
    };
  }
}

function parseStartParamCredentials(rawParam: string): InviteCredentials | null {
  if (!rawParam) {
    return null;
  }
  if (rawParam.startsWith("g_")) {
    try {
      let encoded = rawParam.slice(2).replace(/-/g, "+").replace(/_/g, "/");
      while (encoded.length % 4 !== 0) {
        encoded += "=";
      }
      const decodedText = atob(encoded);
      const parsed = JSON.parse(decodedText) as { r?: string; p?: string };
      if (parsed.r && parsed.p) {
        return {
          roomCode: String(parsed.r).trim().toUpperCase(),
          password: String(parsed.p),
        };
      }
    } catch {
      return null;
    }
  }
  return null;
}

function applyDarkTheme(): void {
  const tgApp = window.Telegram?.WebApp;
  tgApp?.ready?.();
  tgApp?.expand?.();
  tgApp?.setBackgroundColor?.("#0b0a14");
  tgApp?.setHeaderColor?.("#0b0a14");
  tgApp?.setBottomBarColor?.("#0b0a14");
}

export default function App() {
  const [mode, setMode] = useState<"home" | "create" | "room">("home");
  const [room, setRoom] = useState<RoomState | null>(null);
  const [errorText, setErrorText] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [justOpenedCase, setJustOpenedCase] = useState<number | null>(null);
  const autoJoinAttemptedRef = useRef<boolean>(false);

  const [inviteMessage, setInviteMessage] = useState<string>("");
  const [maxParticipants, setMaxParticipants] = useState<number>(4);
  const [totalCases, setTotalCases] = useState<number>(6);
  const [prizeTitle, setPrizeTitle] = useState<string>("");
  const [prizeDescription, setPrizeDescription] = useState<string>("");
  const [prizesList, setPrizesList] = useState<PrizeDraft[]>([]);

  const buildHeaders = (): Record<string, string> => {
    const initData = window.Telegram?.WebApp?.initData || "";
    return {
      "Content-Type": "application/json",
      "X-Telegram-Init-Data": initData,
    };
  };

  const joinWithCredentials = async (codeValue: string, passwordValue: string) => {
    const normalizedCode = codeValue.trim().toUpperCase();
    if (!normalizedCode || !passwordValue.trim()) {
      setErrorText("Некорректная кнопка приглашения");
      return;
    }

    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch("/api/rooms/join", {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({
          room_code: normalizedCode,
          password: passwordValue,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось войти в комнату");
        return;
      }
      setRoom(data);
      setMode("room");
    } catch {
      setErrorText("Ошибка сети при входе в комнату");
    } finally {
      setLoading(false);
    }
  };

  const refreshRoom = async (targetRoomId: string) => {
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(targetRoomId)}`, {
        headers: {
          "X-Telegram-Init-Data": window.Telegram?.WebApp?.initData || "",
        },
      });
      if (!response.ok) {
        return;
      }
      const data: RoomState = await response.json();
      setRoom(data);
    } catch {
      // Временный сбой опроса игнорируем
    }
  };

  useEffect(() => {
    applyDarkTheme();

    const startParam = window.Telegram?.WebApp?.initDataUnsafe?.start_param || "";
    const fromStartParam = parseStartParamCredentials(startParam);

    const params = new URLSearchParams(window.location.search);
    const queryCode = (params.get("room") || "").trim().toUpperCase();
    const queryPwd = params.get("pwd") || "";

    const resolvedCode = fromStartParam?.roomCode || queryCode;
    const resolvedPwd = fromStartParam?.password || queryPwd;

    if (resolvedCode && resolvedPwd && !autoJoinAttemptedRef.current) {
      autoJoinAttemptedRef.current = true;
      void joinWithCredentials(resolvedCode, resolvedPwd);
    }
  }, []);

  useEffect(() => {
    if (mode !== "room" || !room?.roomId) {
      return;
    }
    const intervalId = window.setInterval(() => {
      refreshRoom(room.roomId);
    }, 2000);
    return () => window.clearInterval(intervalId);
  }, [mode, room?.roomId]);

  useEffect(() => {
    if (justOpenedCase === null) {
      return;
    }
    const timerId = window.setTimeout(() => {
      setJustOpenedCase(null);
    }, 1100);
    return () => window.clearTimeout(timerId);
  }, [justOpenedCase]);

  const handleAddPrize = () => {
    const cleanTitle = prizeTitle.trim();
    if (!cleanTitle) {
      setErrorText("Укажите название подарка");
      return;
    }
    setErrorText("");
    setPrizesList([
      ...prizesList,
      { title: cleanTitle, description: prizeDescription.trim() },
    ]);
    setPrizeTitle("");
    setPrizeDescription("");
  };

  const handleRemovePrize = (indexToRemove: number) => {
    setPrizesList(prizesList.filter((_, idx) => idx !== indexToRemove));
  };

  const handleCreateRoom = async () => {
    setErrorText("");
    if (prizesList.length > totalCases) {
      setErrorText("Подарков не может быть больше числа кейсов");
      return;
    }
    if (maxParticipants > totalCases) {
      setErrorText("Количество участников не может превышать число кейсов");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/rooms", {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({
          invite_message: inviteMessage.trim(),
          max_participants: maxParticipants,
          total_cases: totalCases,
          prizes: prizesList,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось создать комнату");
        return;
      }
      setRoom(data);
      setMode("room");
    } catch {
      setErrorText("Ошибка сети при создании комнаты");
    } finally {
      setLoading(false);
    }
  };

  const handleMoveParticipant = async (index: number, delta: -1 | 1) => {
    if (!room || !room.isOrganizer || room.status !== "lobby") {
      return;
    }
    const targetIndex = index + delta;
    if (targetIndex < 0 || targetIndex >= room.participants.length) {
      return;
    }

    const updated = [...room.participants];
    const temp = updated[index];
    updated[index] = updated[targetIndex];
    updated[targetIndex] = temp;

    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(room.roomId)}/queue`, {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({
          ordered_telegram_ids: updated.map((item) => item.telegramId),
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось обновить очередь");
        return;
      }
      setRoom(data);
    } catch {
      setErrorText("Ошибка при сохранении очереди");
    } finally {
      setLoading(false);
    }
  };

  const handleRemoveParticipant = async (targetTelegramId: number) => {
    if (!room || !room.isOrganizer || loading) {
      return;
    }
    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch(
        `/api/rooms/${encodeURIComponent(room.roomId)}/participants/${targetTelegramId}`,
        {
          method: "DELETE",
          headers: buildHeaders(),
        }
      );
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось исключить участника");
        return;
      }
      setRoom(data);
    } catch {
      setErrorText("Ошибка при исключении участника");
    } finally {
      setLoading(false);
    }
  };

  const handleStartRaffle = async () => {
    if (!room || !room.isOrganizer || loading) {
      return;
    }
    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(room.roomId)}/start`, {
        method: "POST",
        headers: buildHeaders(),
      });
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось начать розыгрыш");
        return;
      }
      setRoom(data);
    } catch {
      setErrorText("Ошибка при запуске розыгрыша");
    } finally {
      setLoading(false);
    }
  };

  const handlePickCase = async (caseNumber: number) => {
    if (!room || !room.canPick || loading) {
      return;
    }
    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(room.roomId)}/pick`, {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({ case_number: caseNumber }),
      });
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось открыть кейс");
        return;
      }
      setJustOpenedCase(caseNumber);
      setRoom(data);
    } catch {
      setErrorText("Ошибка при открытии кейса");
    } finally {
      setLoading(false);
    }
  };

  const getParticipantName = (tgId: number | null): string => {
    if (tgId === null || !room) {
      return "";
    }
    const found = room.participants.find((item) => item.telegramId === tgId);
    return found ? found.displayName : "Участник";
  };

  const getParticipantOutcomeText = (member: ParticipantItem): string => {
    if (member.pickedCaseNumber === null || !room) {
      return "Не участвовал";
    }
    const chosenCase = room.cases.find((c) => c.caseNumber === member.pickedCaseNumber);
    if (!chosenCase || !chosenCase.isOpened) {
      return `Кейс #${member.pickedCaseNumber}`;
    }
    if (chosenCase.hasPrize && chosenCase.prizeTitle) {
      return chosenCase.prizeDescription
        ? `${chosenCase.prizeTitle} — ${chosenCase.prizeDescription}`
        : chosenCase.prizeTitle;
    }
    return "Пусто";
  };

  return (
    <div className="screen-wrap dark-forced">
      <header className="header-bar">
        <h1 className="app-title">Gift Randomizer</h1>
        {mode !== "home" && (
          <button
            type="button"
            className="btn-ghost"
            onClick={() => {
              setErrorText("");
              setMode("home");
            }}
          >
            На главную
          </button>
        )}
      </header>

      {errorText && <div className="error-box">{errorText}</div>}

      {mode === "home" && (
        <section className="panel choice-panel">
          <p className="panel-note">
            Создайте розыгрыш — бот пришлёт в личку сообщение с кнопкой «Участвовать». Правило: 1 участник — 1 кейс.
          </p>
          <div className="home-stack">
            <button
              type="button"
              className="btn-primary btn-create-hero"
              disabled={loading}
              onClick={() => {
                setErrorText("");
                setMode("create");
              }}
            >
              Создать розыгрыш
            </button>
          </div>
        </section>
      )}

      {mode === "create" && (
        <section className="panel form-stack">
          <h2 className="section-heading">Создать розыгрыш</h2>

          <label className="input-group">
            <span>Сообщение (текст над кнопкой «Участвовать» в личке бота)</span>
            <textarea
              rows={3}
              value={inviteMessage}
              onChange={(e) => setInviteMessage(e.target.value)}
              placeholder="Напишите текст приглашения для участников..."
            />
          </label>

          <div className="two-col">
            <label className="input-group">
              <span>Количество участников</span>
              <input
                type="number"
                min={1}
                max={100}
                value={maxParticipants}
                onChange={(e) => setMaxParticipants(Number(e.target.value))}
              />
            </label>

            <label className="input-group">
              <span>Количество кейсов</span>
              <input
                type="number"
                min={1}
                max={100}
                value={totalCases}
                onChange={(e) => setTotalCases(Number(e.target.value))}
              />
            </label>
          </div>

          <div className="prize-builder">
            <h3 className="sub-heading">Подарки с описанием</h3>
            <p className="panel-note">
              Остальные кейсы автоматически будут пустыми. Призы распределятся случайно при создании.
            </p>

            <input
              type="text"
              value={prizeTitle}
              onChange={(e) => setPrizeTitle(e.target.value)}
              placeholder="Название подарка"
            />
            <textarea
              rows={2}
              value={prizeDescription}
              onChange={(e) => setPrizeDescription(e.target.value)}
              placeholder="Описание подарка"
            />
            <button type="button" className="btn-secondary" onClick={handleAddPrize}>
              Добавить подарок
            </button>

            {prizesList.length > 0 && (
              <ul className="prize-list">
                {prizesList.map((item, idx) => (
                  <li key={`${item.title}-${idx}`} className="prize-row">
                    <div>
                      <strong>{item.title}</strong>
                      {item.description && <p className="prize-desc">{item.description}</p>}
                    </div>
                    <button
                      type="button"
                      className="btn-mini"
                      onClick={() => handleRemovePrize(idx)}
                    >
                      ✕
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <button
            type="button"
            className="btn-primary btn-participate"
            disabled={loading}
            onClick={handleCreateRoom}
          >
            Создать
          </button>
        </section>
      )}

      {mode === "room" && room && (
        <>
          <section className="panel room-meta">
            <div>
              <div className="room-code-line">
                <span>Розыгрыш</span>
                <span className="status-pill">
                  {room.status === "lobby"
                    ? "Ожидание старта"
                    : room.status === "active"
                      ? "Идёт розыгрыш"
                      : "Завершён"}
                </span>
              </div>
              <p className="panel-note">
                Ведущий: {room.hostName} · Участников: {room.participants.length} / {room.maxParticipants} · Кейсов: {room.totalCases}
              </p>
            </div>

            {room.isOrganizer && room.status === "lobby" && (
              <button
                type="button"
                className="btn-primary btn-participate"
                disabled={loading || room.participants.length === 0}
                onClick={handleStartRaffle}
              >
                Начать розыгрыш
              </button>
            )}
          </section>

          {room.status === "active" && room.currentPlayer && (
            <section className="turn-bar">
              <span>
                Сейчас выбирает: <strong>{room.currentPlayer.displayName}</strong>
              </span>
              <span className="turn-tag">
                {room.canPick ? "Ваш ход — выберите область" : "Ожидание хода"}
              </span>
            </section>
          )}

          {room.status === "finished" && (
            <section className="panel results-panel">
              <h2 className="section-heading">Розыгрыш завершён — итоги участников</h2>
              <ul className="results-list">
                {room.participants.map((member) => {
                  const chosenCase =
                    member.pickedCaseNumber !== null
                      ? room.cases.find((c) => c.caseNumber === member.pickedCaseNumber)
                      : undefined;
                  const isWin = Boolean(chosenCase?.isOpened && chosenCase.hasPrize);

                  return (
                    <li
                      key={member.telegramId}
                      className={isWin ? "result-row result-win" : "result-row result-empty"}
                    >
                      <div className="result-person">
                        <strong>{member.displayName}</strong>
                        {member.pickedCaseNumber !== null && (
                          <span className="result-case">Кейс #{member.pickedCaseNumber}</span>
                        )}
                      </div>
                      <span className="result-outcome">{getParticipantOutcomeText(member)}</span>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          <section className="cases-matrix">
            {room.cases.map((caseItem) => {
              const canOpenThis = !caseItem.isOpened && room.canPick && !loading;
              const isJustOpened = caseItem.isOpened && justOpenedCase === caseItem.caseNumber;
              const stateClass = !caseItem.isOpened
                ? canOpenThis
                  ? "slot-closed slot-playable"
                  : "slot-closed slot-locked"
                : caseItem.hasPrize
                  ? "slot-opened slot-gold"
                  : "slot-opened slot-red";
              const animClass = isJustOpened ? " reveal-animate" : "";

              return (
                <button
                  key={caseItem.caseNumber}
                  type="button"
                  className={`slot-card ${stateClass}${animClass}`}
                  disabled={!canOpenThis && caseItem.isOpened}
                  onClick={() => canOpenThis && handlePickCase(caseItem.caseNumber)}
                >
                  <div className="slot-top">
                    <span className="slot-num">#{caseItem.caseNumber}</span>
                    <span className="slot-badge">
                      {!caseItem.isOpened
                        ? canOpenThis
                          ? "ОТКРЫТЬ"
                          : "ЗАКРЫТО"
                        : caseItem.hasPrize
                          ? "УСПЕХ"
                          : "ПУСТО"}
                    </span>
                  </div>

                  {!caseItem.isOpened ? (
                    <div className="slot-closed-content">
                      <span className="slot-closed-title">
                        {canOpenThis ? "Нажмите для выбора" : "Ожидает хода"}
                      </span>
                    </div>
                  ) : (
                    <div className="slot-opened-content">
                      {caseItem.hasPrize ? (
                        <>
                          <strong className="slot-prize-title">{caseItem.prizeTitle}</strong>
                          {caseItem.prizeDescription && (
                            <p className="slot-prize-desc">{caseItem.prizeDescription}</p>
                          )}
                          <span className="slot-winner">
                            Получил: {getParticipantName(caseItem.openedByTelegramId)}
                          </span>
                        </>
                      ) : (
                        <>
                          <strong className="slot-fail-title">Пусто</strong>
                          <span className="slot-winner">
                            Открыл: {getParticipantName(caseItem.openedByTelegramId)}
                          </span>
                        </>
                      )}
                    </div>
                  )}
                </button>
              );
            })}
          </section>

          <section className="panel">
            <h2 className="section-heading">Участники</h2>
            <ol className="queue-list">
              {room.participants.map((member, idx) => {
                const isTurnNow = room.status === "active" && idx === room.currentTurnIndex;
                return (
                  <li
                    key={member.telegramId}
                    className={isTurnNow ? "queue-row active-row" : "queue-row"}
                  >
                    <div className="queue-person">
                      <strong>#{idx + 1}</strong>
                      <span>{member.displayName}</span>
                      {member.isOrganizer && <span className="org-tag">Ведущий</span>}
                    </div>

                    <div className="queue-right">
                      {member.pickedCaseNumber !== null ? (
                        <span className="picked-tag">Кейс #{member.pickedCaseNumber}</span>
                      ) : isTurnNow ? (
                        <span className="now-tag">Ходит сейчас</span>
                      ) : (
                        <span className="wait-tag">Ждёт</span>
                      )}

                      {room.isOrganizer && room.status === "lobby" && (
                        <div className="order-controls">
                          <button
                            type="button"
                            className="btn-mini"
                            disabled={idx === 0 || loading}
                            onClick={() => handleMoveParticipant(idx, -1)}
                          >
                            ↑
                          </button>
                          <button
                            type="button"
                            className="btn-mini"
                            disabled={idx === room.participants.length - 1 || loading}
                            onClick={() => handleMoveParticipant(idx, 1)}
                          >
                            ↓
                          </button>
                        </div>
                      )}

                      {room.isOrganizer && (
                        <button
                          type="button"
                          className="btn-kick"
                          disabled={loading}
                          onClick={() => handleRemoveParticipant(member.telegramId)}
                        >
                          Исключить
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>
        </>
      )}
    </div>
  );
}

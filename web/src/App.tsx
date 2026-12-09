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
  description: string;
  organizerName: string;
  isOrganizer: boolean;
  isMember: boolean;
  maxParticipants: number;
  totalCases: number;
  remainingPrizes: number;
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

export default function App() {
  const [mode, setMode] = useState<"home" | "create" | "room">("home");
  const [room, setRoom] = useState<RoomState | null>(null);
  const [errorText, setErrorText] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [burstingCase, setBurstingCase] = useState<number | null>(null);
  const [burstKind, setBurstKind] = useState<"prize" | "empty" | null>(null);
  const autoJoinAttemptedRef = useRef<boolean>(false);

  const [descriptionInput, setDescriptionInput] = useState<string>("");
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

  const triggerOpeningEffect = (caseNumber: number, kind: "prize" | "empty") => {
    setBurstingCase(caseNumber);
    setBurstKind(kind);
    window.setTimeout(() => {
      setBurstingCase((current) => (current === caseNumber ? null : current));
      setBurstKind(null);
    }, 1150);
  };

  const joinWithCredentials = async (codeValue: string, passwordValue: string) => {
    const normalizedCode = codeValue.trim().toUpperCase();
    if (!normalizedCode || !passwordValue.trim()) {
      setErrorText("Откройте розыгрыш по ссылке приглашения");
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
        setErrorText(data.detail || "Не удалось войти в розыгрыш");
        return;
      }
      setRoom(data);
      setMode("room");
    } catch {
      setErrorText("Ошибка сети при входе в розыгрыш");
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
      setRoom((prev) => ({
        ...data,
        description: data.description || prev?.description || "",
      }));
    } catch {
      // Временный сбой опроса игнорируем
    }
  };

  useEffect(() => {
    window.Telegram?.WebApp?.ready?.();
    window.Telegram?.WebApp?.expand?.();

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
      setErrorText("Подарков не может быть больше числа коробок");
      return;
    }
    if (maxParticipants > totalCases) {
      setErrorText("Количество участников не может превышать число коробок");
      return;
    }

    setLoading(true);
    try {
      const response = await fetch("/api/rooms", {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({
          description: descriptionInput.trim(),
          max_participants: maxParticipants,
          total_cases: totalCases,
          prizes: prizesList,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось создать розыгрыш");
        return;
      }
      setRoom(data);
      setMode("room");
    } catch {
      setErrorText("Ошибка сети при создании розыгрыша");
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
      setRoom((prev) => ({
        ...data,
        description: data.description || prev?.description || "",
      }));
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
      setRoom((prev) => ({
        ...data,
        description: data.description || prev?.description || "",
      }));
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
      setRoom((prev) => ({
        ...data,
        description: data.description || prev?.description || "",
      }));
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
      const data: RoomState & { detail?: string } = await response.json();
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось открыть коробку");
        return;
      }
      const openedCase = data.cases.find((item) => item.caseNumber === caseNumber);
      triggerOpeningEffect(caseNumber, openedCase?.hasPrize ? "prize" : "empty");
      setRoom((prev) => ({
        ...data,
        description: data.description || prev?.description || "",
      }));
    } catch {
      setErrorText("Ошибка при открытии коробки");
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

  return (
    <div className="screen-wrap">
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
            Открывайте коробки по очереди: один участник — одна коробка.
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
          <h2 className="section-heading">Новый розыгрыш</h2>

          <label className="input-group">
            <span>Описание</span>
            <textarea
              rows={3}
              value={descriptionInput}
              onChange={(e) => setDescriptionInput(e.target.value)}
              placeholder="Расскажите о розыгрыше или подарках"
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
              <span>Количество коробок</span>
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
            <h3 className="sub-heading">Подарки</h3>
            <p className="panel-note">
              Остальные коробки будут пустыми. Подарки распределятся случайно.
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
            className="btn-primary"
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
            <div className="room-header-info">
              <div className="room-code-line">
                <span>
                  Организатор: <strong>{room.organizerName}</strong>
                </span>
                <span className="status-pill">
                  {room.status === "lobby"
                    ? "Ожидание старта"
                    : room.status === "active"
                      ? "Идёт розыгрыш"
                      : "Завершён"}
                </span>
              </div>

              {room.description && <p className="room-description">{room.description}</p>}

              <div className="stats-strip">
                <span className="stat-badge">
                  Участники: {room.participants.length} / {room.maxParticipants}
                </span>
                <span className="stat-badge">Коробок: {room.totalCases}</span>
                <span className="stat-badge gift-counter">
                  Осталось подарков: {room.remainingPrizes}
                </span>
              </div>
            </div>

            {room.isOrganizer && room.status === "lobby" && (
              <button
                type="button"
                className="btn-primary"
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
                {room.canPick ? "Ваш ход — выберите коробку" : "Ожидание хода"}
              </span>
            </section>
          )}

          {room.status === "finished" && (
            <section className="turn-bar finished-bar">
              <strong>Розыгрыш завершён.</strong>
            </section>
          )}

          <section className="cases-matrix">
            {room.cases.map((caseItem) => {
              const canOpenThis = !caseItem.isOpened && room.canPick && !loading;
              const isBursting = burstingCase === caseItem.caseNumber;
              const tileStateClass = caseItem.isOpened
                ? caseItem.hasPrize
                  ? "box-card is-opened-gift"
                  : "box-card is-opened-empty"
                : canOpenThis
                  ? "box-card is-closed-playable"
                  : "box-card is-closed-locked";

              const effectClass = isBursting
                ? burstKind === "prize"
                  ? " burst-fireworks"
                  : " burst-crimson"
                : "";

              return (
                <button
                  key={caseItem.caseNumber}
                  type="button"
                  className={`${tileStateClass}${effectClass}`}
                  disabled={!canOpenThis}
                  onClick={() => handlePickCase(caseItem.caseNumber)}
                >
                  {isBursting && burstKind === "prize" && (
                    <span className="fireworks-layer" aria-hidden="true">
                      <span className="spark spark-1" />
                      <span className="spark spark-2" />
                      <span className="spark spark-3" />
                      <span className="spark spark-4" />
                      <span className="spark spark-5" />
                      <span className="spark spark-6" />
                    </span>
                  )}

                  {isBursting && burstKind === "empty" && (
                    <span className="crimson-flash-layer" aria-hidden="true" />
                  )}

                  {!caseItem.isOpened ? (
                    <div className="gift-box-closed">
                      <div className="box-lid-row">
                        <span className="box-num">#{caseItem.caseNumber}</span>
                        <span className="box-ribbon-v" />
                      </div>
                      <div className="box-body-closed">
                        <span className="box-ribbon-h" />
                        <span className="box-bow">✦</span>
                        <span className="box-hint">
                          {canOpenThis ? "Открыть коробку" : "Закрыта"}
                        </span>
                      </div>
                    </div>
                  ) : caseItem.hasPrize ? (
                    <div className="gift-box-prize">
                      <div className="box-header-mini">
                        <span className="box-num">#{caseItem.caseNumber}</span>
                        <span className="gold-pill">ПОДАРОК</span>
                      </div>
                      <div className="gold-core">
                        <strong className="prize-title">{caseItem.prizeTitle}</strong>
                        {caseItem.prizeDescription && (
                          <p className="prize-sub">{caseItem.prizeDescription}</p>
                        )}
                      </div>
                      <span className="box-winner">
                        {getParticipantName(caseItem.openedByTelegramId)}
                      </span>
                    </div>
                  ) : (
                    <div className="gift-box-empty">
                      <div className="box-header-mini">
                        <span className="box-num">#{caseItem.caseNumber}</span>
                        <span className="empty-pill">ПУСТО</span>
                      </div>
                      <div className="empty-cavity">
                        <span className="empty-mark">∅</span>
                        <strong className="empty-text">Пустая коробка</strong>
                      </div>
                      <span className="box-winner">
                        {getParticipantName(caseItem.openedByTelegramId)}
                      </span>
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
                      {member.isOrganizer && <span className="org-tag">Организатор</span>}
                    </div>

                    <div className="queue-right">
                      {member.pickedCaseNumber !== null ? (
                        <span className="picked-tag">Коробка #{member.pickedCaseNumber}</span>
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

import { useEffect, useRef, useState } from "react";
import { CasesMatrix, type MatrixCaseItem } from "./components/CasesMatrix";
import {
  CreateRoomForm,
  type PrizeDraft,
  type QueueMode,
} from "./components/CreateRoomForm";
import { FinishedResultsPanel } from "./components/FinishedResultsPanel";
import {
  ParticipantsQueue,
  type QueueParticipantItem,
} from "./components/ParticipantsQueue";
import "./styles.css";
import {
  applyDarkTheme,
  closeWebApp,
  extractInviteCredentialsFromLocation,
  getTelegramInitData,
} from "./telegram";

interface RoomState {
  roomId: string;
  hostName: string;
  hostUsername?: string | null;
  hostParticipates?: boolean;
  isOrganizer: boolean;
  isMember: boolean;
  maxParticipants: number;
  totalCases: number;
  closedCasesCount?: number;
  queueMode?: QueueMode;
  queueFirstX?: number | null;
  status: "lobby" | "active" | "finished";
  currentTurnIndex: number;
  currentPlayer: QueueParticipantItem | null;
  canPick: boolean;
  participants: QueueParticipantItem[];
  cases: MatrixCaseItem[];
}

const ROOM_UNAVAILABLE_MESSAGE = "Комната не найдена, либо розыгрыш завершен";

function formatRoomStatusBadge(status: RoomState["status"]): string {
  if (status === "lobby") {
    return "Розыгрыш · Ожидание старта";
  }
  if (status === "active") {
    return "Розыгрыш · Идёт розыгрыш";
  }
  return "Розыгрыш · Завершён";
}

function extractHandleFromParticipants(
  participants: QueueParticipantItem[],
): string | null {
  const organizer = participants.find((item) => item.isOrganizer);
  if (!organizer) {
    return null;
  }
  const match = organizer.displayName.match(/@([A-Za-z0-9_]{3,})/);
  return match ? match[1] : null;
}

function formatHostDisplay(
  hostName: string,
  hostUsername?: string | null,
  participants: QueueParticipantItem[] = [],
): string {
  const cleanName = hostName.trim() || "Ведущий";
  const cleanHandle =
    hostUsername?.trim().replace(/^@+/, "") ||
    extractHandleFromParticipants(participants);

  if (!cleanHandle) {
    return cleanName;
  }
  if (cleanName.toLowerCase().includes(`@${cleanHandle.toLowerCase()}`)) {
    return cleanName;
  }
  return `${cleanName} (@${cleanHandle})`;
}

export default function App() {
  const [mode, setMode] = useState<"create" | "room" | "unavailable">("create");
  const [room, setRoom] = useState<RoomState | null>(null);
  const [errorText, setErrorText] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [justOpenedCase, setJustOpenedCase] = useState<number | null>(null);
  const autoJoinAttemptedRef = useRef<boolean>(false);
  const activeRoomIdRef = useRef<string | null>(null);

  const buildHeaders = (): Record<string, string> => ({
    "Content-Type": "application/json",
    "X-Telegram-Init-Data": getTelegramInitData(),
  });

  const applyRoomState = (nextRoom: RoomState) => {
    activeRoomIdRef.current = nextRoom.roomId;
    setRoom(nextRoom);
    setMode("room");
  };

  const markRoomUnavailable = () => {
    activeRoomIdRef.current = null;
    setRoom(null);
    setMode("unavailable");
    setErrorText(ROOM_UNAVAILABLE_MESSAGE);
  };

  const joinWithCredentials = async (codeValue: string, passwordValue: string) => {
    const normalizedCode = codeValue.trim().toUpperCase();
    if (!normalizedCode || !passwordValue.trim()) {
      markRoomUnavailable();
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
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 404 || response.status === 400) {
          markRoomUnavailable();
        } else {
          setErrorText(data.detail || "Не удалось войти в комнату");
        }
        return;
      }
      applyRoomState(data);
    } catch {
      setErrorText("Ошибка сети при входе в комнату");
    } finally {
      setLoading(false);
    }
  };

  const refreshRoom = async (targetRoomId: string): Promise<boolean> => {
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(targetRoomId)}`, {
        headers: {
          "X-Telegram-Init-Data": getTelegramInitData(),
        },
      });
      if (activeRoomIdRef.current !== targetRoomId) {
        return false;
      }
      if (response.status === 404) {
        markRoomUnavailable();
        return false;
      }
      if (response.status === 401) {
        const data = await response.json().catch(() => ({}));
        setErrorText(data.detail || "Сессия initData устарела, перезапустите приложение");
        return false;
      }
      if (!response.ok) {
        return true;
      }
      const data: RoomState = await response.json();
      if (activeRoomIdRef.current !== targetRoomId) {
        return false;
      }
      setRoom(data);
      return data.status !== "finished";
    } catch {
      return true;
    }
  };

  useEffect(() => {
    applyDarkTheme();
    const creds = extractInviteCredentialsFromLocation();
    if (creds && !autoJoinAttemptedRef.current) {
      autoJoinAttemptedRef.current = true;
      void joinWithCredentials(creds.roomCode, creds.password);
    } else {
      setMode("create");
    }
  }, []);

  useEffect(() => {
    if (mode !== "room" || !room?.roomId || room.status === "finished") {
      return;
    }
    const targetRoomId = room.roomId;
    const intervalId = window.setInterval(async () => {
      const shouldContinue = await refreshRoom(targetRoomId);
      if (!shouldContinue) {
        window.clearInterval(intervalId);
      }
    }, 2000);
    return () => window.clearInterval(intervalId);
  }, [mode, room?.roomId, room?.status]);

  useEffect(() => {
    if (justOpenedCase === null) {
      return;
    }
    const timerId = window.setTimeout(() => {
      setJustOpenedCase(null);
    }, 1100);
    return () => window.clearTimeout(timerId);
  }, [justOpenedCase]);

  const handleCreateRoom = async (payload: {
    inviteMessage: string;
    maxParticipants: number;
    totalCases: number;
    hostParticipates: boolean;
    queueMode: QueueMode;
    queueFirstX: number | null;
    prizes: PrizeDraft[];
  }) => {
    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch("/api/rooms", {
        method: "POST",
        headers: buildHeaders(),
        body: JSON.stringify({
          invite_message: payload.inviteMessage,
          max_participants: payload.maxParticipants,
          total_cases: payload.totalCases,
          host_participates: payload.hostParticipates,
          queue_mode: payload.queueMode,
          queue_first_x: payload.queueFirstX,
          prizes: payload.prizes,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        setErrorText(data.detail || "Не удалось создать розыгрыш");
        return;
      }
      closeWebApp();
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
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 404) {
          markRoomUnavailable();
        } else {
          setErrorText(data.detail || "Не удалось обновить очередь");
        }
        return;
      }
      applyRoomState(data);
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
        },
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 404) {
          markRoomUnavailable();
        } else {
          setErrorText(data.detail || "Не удалось исключить участника");
        }
        return;
      }
      applyRoomState(data);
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
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 404) {
          markRoomUnavailable();
        } else {
          setErrorText(data.detail || "Не удалось начать розыгрыш");
        }
        return;
      }
      applyRoomState(data);
    } catch {
      setErrorText("Ошибка при запуске розыгрыша");
    } finally {
      setLoading(false);
    }
  };

  const handleFinishRaffle = async () => {
    if (!room || !room.isOrganizer || loading) {
      return;
    }
    setLoading(true);
    setErrorText("");
    try {
      const response = await fetch(`/api/rooms/${encodeURIComponent(room.roomId)}/finish`, {
        method: "POST",
        headers: buildHeaders(),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 404) {
          markRoomUnavailable();
        } else {
          setErrorText(data.detail || "Не удалось завершить розыгрыш");
        }
        return;
      }
      applyRoomState(data);
    } catch {
      setErrorText("Ошибка при завершении розыгрыша");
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
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 404) {
          markRoomUnavailable();
        } else {
          setErrorText(data.detail || "Не удалось открыть кейс");
        }
        return;
      }
      setJustOpenedCase(caseNumber);
      applyRoomState(data);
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

  const hostParticipates = room?.hostParticipates !== false;
  const activeParticipantsCount = room
    ? room.participants.filter((item) =>
        hostParticipates
          ? item.inActiveQueue !== false
          : !(item.isOrganizer && item.inActiveQueue === false) &&
            item.inActiveQueue !== false,
      ).length
    : 0;
  const hostLabel = room
    ? formatHostDisplay(room.hostName, room.hostUsername, room.participants)
    : "Ведущий";

  return (
    <div className="screen-wrap dark-forced">
      <header className="header-bar">
        <h1 className="app-title">Gift Randomizer</h1>
      </header>

      {mode === "unavailable" && (
        <section className="panel unavailable-panel">
          <div className="error-box">{errorText || ROOM_UNAVAILABLE_MESSAGE}</div>
        </section>
      )}

      {mode !== "unavailable" && errorText && (
        <div className="error-box">{errorText}</div>
      )}

      {mode === "create" && (
        <CreateRoomForm
          loading={loading}
          onValidationError={setErrorText}
          onSubmit={handleCreateRoom}
        />
      )}

      {mode === "room" && room && (
        <>
          <section className="panel room-meta">
            <div>
              <div className="room-code-line">
                <span className="status-pill">{formatRoomStatusBadge(room.status)}</span>
              </div>
              <p className="panel-note">
                Ведущий: {hostLabel}
                {!hostParticipates ? " (вне списка)" : ""} · Участников:{" "}
                {activeParticipantsCount} / {room.maxParticipants} · Кейсов: {room.totalCases}
              </p>
            </div>

            {room.isOrganizer && room.status === "lobby" && (
              <button
                type="button"
                className="btn-primary btn-participate btn-green"
                disabled={loading || activeParticipantsCount === 0}
                onClick={() => void handleStartRaffle()}
              >
                Начать розыгрыш
              </button>
            )}

            {room.isOrganizer && room.status === "active" && (
              <button
                type="button"
                className="btn-secondary btn-finish"
                disabled={loading}
                onClick={() => void handleFinishRaffle()}
              >
                Завершить розыгрыш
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
            <FinishedResultsPanel
              participants={room.participants}
              cases={room.cases}
              hostParticipates={hostParticipates}
            />
          )}

          <CasesMatrix
            cases={room.cases}
            canPick={room.canPick}
            loading={loading}
            justOpenedCase={justOpenedCase}
            getParticipantName={getParticipantName}
            onPickCase={handlePickCase}
          />

          <ParticipantsQueue
            participants={room.participants}
            status={room.status}
            currentTurnIndex={room.currentTurnIndex}
            queueMode={room.queueMode}
            queueFirstX={room.queueFirstX}
            hostParticipates={hostParticipates}
            isOrganizer={room.isOrganizer}
            loading={loading}
            onMoveParticipant={handleMoveParticipant}
            onRemoveParticipant={handleRemoveParticipant}
          />
        </>
      )}
    </div>
  );
}

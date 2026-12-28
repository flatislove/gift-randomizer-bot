export type QueueMode = "random" | "custom" | "join_order" | "first_x";

export interface QueueParticipantItem {
  telegramId: number;
  displayName: string;
  queueOrder: number;
  pickedCaseNumber: number | null;
  isOrganizer: boolean;
  inActiveQueue?: boolean;
}

interface ParticipantsQueueProps {
  participants: QueueParticipantItem[];
  status: "lobby" | "active" | "finished";
  currentTurnIndex: number;
  queueMode?: QueueMode;
  queueFirstX?: number | null;
  isOrganizer: boolean;
  loading: boolean;
  onMoveParticipant: (index: number, delta: -1 | 1) => Promise<void>;
  onRemoveParticipant: (targetTelegramId: number) => Promise<void>;
}

const QUEUE_MODE_LABELS: Record<QueueMode, string> = {
  random: "Рандом",
  custom: "Свой порядок",
  join_order: "Порядок присоединения",
  first_x: "Первые Х",
};

export function ParticipantsQueue({
  participants,
  status,
  currentTurnIndex,
  queueMode = "join_order",
  queueFirstX = null,
  isOrganizer,
  loading,
  onMoveParticipant,
  onRemoveParticipant,
}: ParticipantsQueueProps) {
  const modeLabel = QUEUE_MODE_LABELS[queueMode] ?? QUEUE_MODE_LABELS.join_order;
  const hasExplicitActiveFlags = participants.some(
    (member) => typeof member.inActiveQueue === "boolean",
  );
  const firstXLimit =
    queueMode === "first_x" && queueFirstX && queueFirstX > 0
      ? queueFirstX
      : participants.length;

  const activeQueueIndices = participants
    .map((member, idx) => {
      const inActive = hasExplicitActiveFlags
        ? member.inActiveQueue !== false
        : queueMode !== "first_x" || idx < firstXLimit;
      return { member, idx, inActive };
    })
    .filter(({ inActive }) => inActive);

  const activeTurnMemberIdx =
    status === "active" &&
    currentTurnIndex >= 0 &&
    currentTurnIndex < activeQueueIndices.length
      ? activeQueueIndices[currentTurnIndex].idx
      : -1;

  return (
    <section className="panel" aria-label="Очередь участников">
      <div className="section-header-row">
        <h2 className="section-heading">Участники ({participants.length})</h2>
        <span className="mode-badge">
          {modeLabel}
          {queueMode === "first_x" && queueFirstX ? ` (${queueFirstX})` : ""}
        </span>
      </div>

      {participants.length === 0 ? (
        <p className="panel-note">Участников пока нет.</p>
      ) : (
        <ol className="queue-list">
          {participants.map((member, idx) => {
            const isInActiveQueue = hasExplicitActiveFlags
              ? member.inActiveQueue !== false
              : queueMode !== "first_x" || idx < firstXLimit;
            const isTurnNow =
              status === "active" && isInActiveQueue && idx === activeTurnMemberIdx;
            const displayName = member.displayName.trim() || "Участник";

            return (
              <li
                key={member.telegramId}
                className={
                  isTurnNow
                    ? "queue-row active-row"
                    : !isInActiveQueue
                      ? "queue-row inactive-queue-row"
                      : "queue-row"
                }
              >
                <div className="queue-person">
                  <strong>#{idx + 1}</strong>
                  <span>{displayName}</span>
                  {member.isOrganizer && <span className="org-tag">Ведущий</span>}
                  {!isInActiveQueue && (
                    <span className="skipped-tag">Вне первых {firstXLimit}</span>
                  )}
                </div>

                <div className="queue-right">
                  {member.pickedCaseNumber !== null ? (
                    <span className="picked-tag">Кейс #{member.pickedCaseNumber}</span>
                  ) : isTurnNow ? (
                    <span className="now-tag">Ходит сейчас</span>
                  ) : !isInActiveQueue ? (
                    <span className="wait-tag">Вне очереди</span>
                  ) : (
                    <span className="wait-tag">Ждёт</span>
                  )}

                  {isOrganizer && status === "lobby" && (
                    <div className="order-controls">
                      <button
                        type="button"
                        className="btn-mini"
                        aria-label={`Поднять ${displayName}`}
                        disabled={idx === 0 || loading}
                        onClick={() => void onMoveParticipant(idx, -1)}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="btn-mini"
                        aria-label={`Опустить ${displayName}`}
                        disabled={idx === participants.length - 1 || loading}
                        onClick={() => void onMoveParticipant(idx, 1)}
                      >
                        ↓
                      </button>
                    </div>
                  )}

                  {isOrganizer && !member.isOrganizer && (
                    <button
                      type="button"
                      className="btn-kick"
                      aria-label={`Исключить ${displayName}`}
                      disabled={loading}
                      onClick={() => void onRemoveParticipant(member.telegramId)}
                    >
                      Исключить
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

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
  hostParticipates?: boolean;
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
  hostParticipates,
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

  const isMemberInActiveQueue = (member: QueueParticipantItem, idx: number): boolean => {
    if (hostParticipates === false && member.isOrganizer) {
      return false;
    }
    if (hasExplicitActiveFlags) {
      return member.inActiveQueue !== false;
    }
    return queueMode !== "first_x" || idx < firstXLimit;
  };

  const activeQueueIndices = participants
    .map((member, idx) => ({ member, idx, inActive: isMemberInActiveQueue(member, idx) }))
    .filter(({ inActive }) => inActive);

  const activeCount = activeQueueIndices.length;

  const activeTurnMemberIdx =
    status === "active" &&
    currentTurnIndex >= 0 &&
    currentTurnIndex < activeQueueIndices.length
      ? activeQueueIndices[currentTurnIndex].idx
      : -1;

  return (
    <section className="panel" aria-label="Очередь участников">
      <div className="section-header-row">
        <h2 className="section-heading">Участники ({activeCount})</h2>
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
            const isInActiveQueue = isMemberInActiveQueue(member, idx);
            const isNonPlayingHost = member.isOrganizer && !isInActiveQueue;
            const isTurnNow =
              status === "active" && isInActiveQueue && idx === activeTurnMemberIdx;
            const displayName = member.displayName.trim() || "Участник";

            const activePosition = activeQueueIndices.findIndex(
              (entry) => entry.idx === idx,
            );
            const orderLabel = isInActiveQueue ? `#${activePosition + 1}` : "—";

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
                  <strong>{orderLabel}</strong>
                  <span>{displayName}</span>
                  {member.isOrganizer && <span className="org-tag">Ведущий</span>}
                  {isNonPlayingHost ? (
                    <span className="skipped-tag">Не участвует</span>
                  ) : (
                    !isInActiveQueue &&
                    queueMode === "first_x" && (
                      <span className="skipped-tag">Вне первых {firstXLimit}</span>
                    )
                  )}
                </div>

                <div className="queue-right">
                  {member.pickedCaseNumber !== null ? (
                    <span className="picked-tag">Кейс #{member.pickedCaseNumber}</span>
                  ) : isTurnNow ? (
                    <span className="now-tag">Ходит сейчас</span>
                  ) : isNonPlayingHost ? (
                    <span className="wait-tag">Наблюдает</span>
                  ) : !isInActiveQueue ? (
                    <span className="wait-tag">Вне очереди</span>
                  ) : (
                    <span className="wait-tag">Ждёт</span>
                  )}

                  {isOrganizer && status === "lobby" && isInActiveQueue && (
                    <div className="order-controls">
                      <button
                        type="button"
                        className="btn-mini"
                        aria-label={`Поднять ${displayName}`}
                        disabled={activePosition <= 0 || loading}
                        onClick={() => void onMoveParticipant(idx, -1)}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="btn-mini"
                        aria-label={`Опустить ${displayName}`}
                        disabled={activePosition >= activeQueueIndices.length - 1 || loading}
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

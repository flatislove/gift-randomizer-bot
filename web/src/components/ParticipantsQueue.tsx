export interface QueueParticipantItem {
  telegramId: number;
  displayName: string;
  queueOrder: number;
  pickedCaseNumber: number | null;
  isOrganizer: boolean;
}

interface ParticipantsQueueProps {
  participants: QueueParticipantItem[];
  status: "lobby" | "active" | "finished";
  currentTurnIndex: number;
  isOrganizer: boolean;
  loading: boolean;
  onMoveParticipant: (index: number, delta: -1 | 1) => Promise<void>;
  onRemoveParticipant: (targetTelegramId: number) => Promise<void>;
}

export function ParticipantsQueue({
  participants,
  status,
  currentTurnIndex,
  isOrganizer,
  loading,
  onMoveParticipant,
  onRemoveParticipant,
}: ParticipantsQueueProps) {
  return (
    <section className="panel">
      <h2 className="section-heading">Участники</h2>
      <ol className="queue-list">
        {participants.map((member, idx) => {
          const isTurnNow = status === "active" && idx === currentTurnIndex;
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

                {isOrganizer && status === "lobby" && (
                  <div className="order-controls">
                    <button
                      type="button"
                      className="btn-mini"
                      disabled={idx === 0 || loading}
                      onClick={() => void onMoveParticipant(idx, -1)}
                    >
                      ↑
                    </button>
                    <button
                      type="button"
                      className="btn-mini"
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
    </section>
  );
}

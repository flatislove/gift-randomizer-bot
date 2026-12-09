import { useState } from "react";

export type QueueMode = "random" | "custom" | "join_order" | "first_x";

export interface PrizeDraft {
  title: string;
  description: string;
}

interface CreateRoomFormProps {
  loading: boolean;
  onValidationError: (message: string) => void;
  onSubmit: (payload: {
    inviteMessage: string;
    maxParticipants: number;
    totalCases: number;
    queueMode: QueueMode;
    queueFirstX: number | null;
    prizes: PrizeDraft[];
  }) => Promise<void>;
}

function clampCount(rawValue: string): number {
  const parsed = Math.floor(Number(rawValue));
  if (!Number.isFinite(parsed)) {
    return 1;
  }
  return Math.max(1, Math.min(100, parsed));
}

export function CreateRoomForm({
  loading,
  onValidationError,
  onSubmit,
}: CreateRoomFormProps) {
  const [inviteMessage, setInviteMessage] = useState<string>("");
  const [maxParticipants, setMaxParticipants] = useState<number>(4);
  const [totalCases, setTotalCases] = useState<number>(6);
  const [queueMode, setQueueMode] = useState<QueueMode>("join_order");
  const [queueFirstX, setQueueFirstX] = useState<number>(2);
  const [prizeTitle, setPrizeTitle] = useState<string>("");
  const [prizeDescription, setPrizeDescription] = useState<string>("");
  const [prizesList, setPrizesList] = useState<PrizeDraft[]>([]);

  const handleMaxParticipantsChange = (nextMax: number) => {
    setMaxParticipants(nextMax);
    if (queueFirstX > nextMax) {
      setQueueFirstX(nextMax);
    }
  };

  const handleQueueModeChange = (nextMode: QueueMode) => {
    setQueueMode(nextMode);
    if (nextMode === "first_x") {
      setQueueFirstX((prev) => Math.max(1, Math.min(maxParticipants, prev || 1)));
    }
  };

  const handleAddPrize = () => {
    const cleanTitle = prizeTitle.trim();
    if (!cleanTitle) {
      onValidationError("Укажите название подарка");
      return;
    }
    onValidationError("");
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

  const handleCreateClick = async () => {
    onValidationError("");
    if (prizesList.length > totalCases) {
      onValidationError("Подарков не может быть больше числа кейсов");
      return;
    }
    if (maxParticipants > totalCases) {
      onValidationError("Количество участников не может превышать число кейсов");
      return;
    }
    if (queueMode === "first_x" && (queueFirstX < 1 || queueFirstX > maxParticipants)) {
      onValidationError("Для режима «первые Х» укажите X от 1 до лимита участников");
      return;
    }
    await onSubmit({
      inviteMessage: inviteMessage.trim(),
      maxParticipants,
      totalCases,
      queueMode,
      queueFirstX: queueMode === "first_x" ? queueFirstX : null,
      prizes: prizesList,
    });
  };

  return (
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
            onChange={(e) => handleMaxParticipantsChange(clampCount(e.target.value))}
          />
        </label>

        <label className="input-group">
          <span>Количество кейсов</span>
          <input
            type="number"
            min={1}
            max={100}
            value={totalCases}
            onChange={(e) => setTotalCases(clampCount(e.target.value))}
          />
        </label>
      </div>

      <div className="two-col">
        <label className="input-group">
          <span>Режим очереди</span>
          <select
            value={queueMode}
            onChange={(e) => handleQueueModeChange(e.target.value as QueueMode)}
          >
            <option value="random">Рандом</option>
            <option value="custom">Свой порядок</option>
            <option value="join_order">Порядок присоединения</option>
            <option value="first_x">Первые Х</option>
          </select>
        </label>

        {queueMode === "first_x" && (
          <label className="input-group">
            <span>Сколько первых участников (X)</span>
            <input
              type="number"
              min={1}
              max={maxParticipants}
              value={queueFirstX}
              onChange={(e) =>
                setQueueFirstX(Math.min(maxParticipants, clampCount(e.target.value)))
              }
            />
          </label>
        )}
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
        className="btn-primary btn-participate btn-green"
        disabled={loading}
        onClick={handleCreateClick}
      >
        Создать розыгрыш
      </button>
    </section>
  );
}

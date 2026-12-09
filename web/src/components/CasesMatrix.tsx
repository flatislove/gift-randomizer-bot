export interface MatrixCaseItem {
  caseNumber: number;
  isOpened: boolean;
  hasPrize: boolean | null;
  prizeTitle: string | null;
  prizeDescription: string | null;
  openedByTelegramId: number | null;
}

interface CasesMatrixProps {
  cases: MatrixCaseItem[];
  canPick: boolean;
  loading: boolean;
  justOpenedCase: number | null;
  getParticipantName: (tgId: number | null) => string;
  onPickCase: (caseNumber: number) => Promise<void>;
}

export function CasesMatrix({
  cases,
  canPick,
  loading,
  justOpenedCase,
  getParticipantName,
  onPickCase,
}: CasesMatrixProps) {
  return (
    <section className="cases-matrix">
      {cases.map((caseItem) => {
        const canOpenThis = !caseItem.isOpened && canPick && !loading;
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
            onClick={() => canOpenThis && void onPickCase(caseItem.caseNumber)}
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
  );
}

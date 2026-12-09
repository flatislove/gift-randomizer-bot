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

export function resolveCasesColumns(totalCases: number): 2 | 3 {
  if (totalCases <= 4) {
    return 2;
  }
  if (totalCases % 3 === 0) {
    return 3;
  }
  if (totalCases % 2 === 0 && totalCases <= 6) {
    return 2;
  }
  return 3;
}

export function CasesMatrix({
  cases,
  canPick,
  loading,
  justOpenedCase,
  getParticipantName,
  onPickCase,
}: CasesMatrixProps) {
  const columnsCount = resolveCasesColumns(cases.length);

  return (
    <section
      className={`cases-matrix cases-cols-${columnsCount}`}
      style={{ gridTemplateColumns: `repeat(${columnsCount}, minmax(0, 1fr))` }}
    >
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
            className={`slot-card slot-compact ${stateClass}${animClass}`}
            disabled={!canOpenThis}
            onClick={() => {
              if (canOpenThis) {
                void onPickCase(caseItem.caseNumber);
              }
            }}
          >
            <div className="slot-top">
              <span className="slot-num">#{caseItem.caseNumber}</span>
              <span className="slot-badge">
                {!caseItem.isOpened
                  ? canOpenThis
                    ? "ОТКРЫТЬ"
                    : "ЗАКРЫТО"
                  : caseItem.hasPrize
                    ? "ПРИЗ"
                    : "ПУСТО"}
              </span>
            </div>

            {!caseItem.isOpened ? (
              <div className="slot-closed-content slot-closed-compact">
                <span className="slot-closed-title">
                  {canOpenThis ? "Выбрать" : canPick ? "Ждёт" : "Закрыто"}
                </span>
              </div>
            ) : (
              <div className="slot-opened-content slot-opened-compact">
                {caseItem.hasPrize ? (
                  <>
                    <strong className="slot-prize-title">{caseItem.prizeTitle}</strong>
                    {caseItem.prizeDescription && (
                      <p className="slot-prize-desc">{caseItem.prizeDescription}</p>
                    )}
                    <span className="slot-winner">
                      {getParticipantName(caseItem.openedByTelegramId)}
                    </span>
                  </>
                ) : (
                  <>
                    <strong className="slot-fail-title">Пусто</strong>
                    <span className="slot-winner">
                      {getParticipantName(caseItem.openedByTelegramId)}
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

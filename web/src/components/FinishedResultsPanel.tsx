export interface ResultParticipant {
  telegramId: number;
  displayName: string;
  pickedCaseNumber: number | null;
}

export interface ResultCase {
  caseNumber: number;
  isOpened: boolean;
  hasPrize: boolean | null;
  prizeTitle: string | null;
  prizeDescription: string | null;
}

interface FinishedResultsPanelProps {
  participants: ResultParticipant[];
  cases: ResultCase[];
}

function formatOutcome(
  member: ResultParticipant,
  casesByNumber: Map<number, ResultCase>,
): string {
  if (member.pickedCaseNumber === null) {
    return "Не участвовал";
  }
  const chosenCase = casesByNumber.get(member.pickedCaseNumber);
  if (!chosenCase || !chosenCase.isOpened) {
    return `Кейс #${member.pickedCaseNumber}`;
  }
  if (chosenCase.hasPrize && chosenCase.prizeTitle) {
    return chosenCase.prizeDescription
      ? `${chosenCase.prizeTitle} — ${chosenCase.prizeDescription}`
      : chosenCase.prizeTitle;
  }
  return "Пусто";
}

export function FinishedResultsPanel({
  participants,
  cases,
}: FinishedResultsPanelProps) {
  const casesByNumber = new Map<number, ResultCase>(
    cases.map((item) => [item.caseNumber, item]),
  );

  return (
    <section className="panel results-panel">
      <h2 className="section-heading">Розыгрыш завершён — итоги участников</h2>
      <ul className="results-list">
        {participants.map((member) => {
          const chosenCase =
            member.pickedCaseNumber !== null
              ? casesByNumber.get(member.pickedCaseNumber)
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
              <span className="result-outcome">
                {formatOutcome(member, casesByNumber)}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

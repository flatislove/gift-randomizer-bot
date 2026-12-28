export interface ResultParticipant {
  telegramId: number;
  displayName: string;
  pickedCaseNumber: number | null;
  isOrganizer?: boolean;
  inActiveQueue?: boolean;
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
  hostParticipates?: boolean;
}

function isNonPlayingHost(
  member: ResultParticipant,
  hostParticipates?: boolean,
): boolean {
  if (hostParticipates === false && member.isOrganizer) {
    return true;
  }
  return member.inActiveQueue === false && member.pickedCaseNumber === null;
}

function formatOutcome(
  member: ResultParticipant,
  casesByNumber: Map<number, ResultCase>,
  hostParticipates?: boolean,
): string {
  if (isNonPlayingHost(member, hostParticipates)) {
    return "Ведущий (вне участия)";
  }
  if (member.pickedCaseNumber === null) {
    return "Не участвовал";
  }
  const chosenCase = casesByNumber.get(member.pickedCaseNumber);
  if (!chosenCase || !chosenCase.isOpened) {
    return `Кейс #${member.pickedCaseNumber}`;
  }
  if (chosenCase.hasPrize) {
    const title = chosenCase.prizeTitle?.trim() || "Приз";
    const description = chosenCase.prizeDescription?.trim();
    return description ? `${title} — ${description}` : title;
  }
  return "Пусто";
}

export function FinishedResultsPanel({
  participants,
  cases,
  hostParticipates,
}: FinishedResultsPanelProps) {
  const casesByNumber = new Map<number, ResultCase>(
    cases.map((item) => [item.caseNumber, item]),
  );

  const playingParticipants = participants.filter(
    (member) => !isNonPlayingHost(member, hostParticipates),
  );
  const nonPlayingHosts = participants.filter((member) =>
    isNonPlayingHost(member, hostParticipates),
  );

  return (
    <section className="panel results-panel" aria-label="Итоги розыгрыша">
      <h2 className="section-heading">Розыгрыш завершён — итоги участников</h2>
      {playingParticipants.length === 0 ? (
        <p className="panel-note">Участников не было.</p>
      ) : (
        <ul className="results-list">
          {playingParticipants.map((member) => {
            const chosenCase =
              member.pickedCaseNumber !== null
                ? casesByNumber.get(member.pickedCaseNumber)
                : undefined;
            const isOpenedCase = Boolean(chosenCase?.isOpened);
            const isWin = Boolean(isOpenedCase && chosenCase?.hasPrize);
            const rowClass = isWin
              ? "result-row result-win"
              : isOpenedCase
                ? "result-row result-empty"
                : "result-row result-neutral";
            const displayName = member.displayName.trim() || "Участник";

            return (
              <li key={member.telegramId} className={rowClass}>
                <div className="result-person">
                  <strong>{displayName}</strong>
                  {member.pickedCaseNumber !== null && (
                    <span className="result-case">Кейс #{member.pickedCaseNumber}</span>
                  )}
                </div>
                <span className="result-outcome">
                  {formatOutcome(member, casesByNumber, hostParticipates)}
                </span>
              </li>
            );
          })}
        </ul>
      )}

      {nonPlayingHosts.length > 0 && (
        <div className="results-host-note">
          <h3 className="sub-heading">Ведущий</h3>
          <ul className="results-list">
            {nonPlayingHosts.map((host) => {
              const displayName = host.displayName.trim() || "Ведущий";
              return (
                <li key={host.telegramId} className="result-row result-neutral">
                  <div className="result-person">
                    <strong>{displayName}</strong>
                  </div>
                  <span className="result-outcome">
                    {formatOutcome(host, casesByNumber, hostParticipates)}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </section>
  );
}

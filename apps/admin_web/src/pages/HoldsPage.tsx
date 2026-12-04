import { useState } from "react";
import { AdminPageHeader } from "../components/ui";
import { useHolds, useVetoHold, type HoldRow } from "../hooks/usePortfolio";

export function HoldsPage() {
  const holds = useHolds();
  const veto = useVetoHold();
  const rows = holds.data?.holds ?? [];
  return (
    <section>
      <AdminPageHeader eyebrow="Paper" title="Holds" />
      {holds.isLoading ? <p>Loading holds.</p> : null}
      {!holds.isLoading && rows.length === 0 ? <p>No holds are waiting.</p> : null}
      {rows.length > 0 ? (
        <table className="table">
          <caption>Orders waiting for the next session</caption>
          <thead>
            <tr>
              <th scope="col">Symbol</th>
              <th scope="col">Side</th>
              <th scope="col">Quantity</th>
              <th scope="col">Status</th>
              <th scope="col">Execute</th>
              <th scope="col">Veto</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <HoldLine key={row.holdId} row={row} pending={veto.isPending} onVeto={veto.mutate} />
            ))}
          </tbody>
        </table>
      ) : null}
      {veto.isError ? <p role="alert">The veto was not saved.</p> : null}
    </section>
  );
}

function formatHongKong(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  const formatted = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Hong_Kong",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(parsed);
  return `${formatted} HKT`;
}

function HoldLine({
  row,
  pending,
  onVeto,
}: {
  readonly row: HoldRow;
  readonly pending: boolean;
  readonly onVeto: (input: { holdId: string; note: string }) => void;
}) {
  const [note, setNote] = useState("");
  return (
    <tr>
      <td>{row.symbol}</td>
      <td>{row.side}</td>
      <td>{row.quantity ?? ""}</td>
      <td>{row.status}</td>
      <td>{formatHongKong(row.executeAt)}</td>
      <td>
        {row.status === "pending" ? (
          <form
            className="d-flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              onVeto({ holdId: row.holdId, note });
            }}
          >
            <label className="visually-hidden" htmlFor={`veto-${row.holdId}`}>
              Veto note for {row.symbol}
            </label>
            <input
              id={`veto-${row.holdId}`}
              className="form-control"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
            <button className="btn btn-outline-danger" type="submit" disabled={pending}>
              Veto
            </button>
          </form>
        ) : null}
      </td>
    </tr>
  );
}

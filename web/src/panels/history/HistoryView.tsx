import type { HistoryItem } from "./api";
import type { HistoryState } from "./watch";

function input(item: HistoryItem): string {
  if (item.source === "event") return `Scheduled: ${item.action ?? "event"}`;
  return item.heard_text ?? "(words not kept)";
}

export function HistoryView({ state }: { state: HistoryState }) {
  if (!state) return <p>Loading...</p>;
  if (!("items" in state)) return <p role="alert">{state.error}</p>;
  return (
    <>
      {state.error && <p role="alert">{state.error}</p>}
      {state.items.length === 0 ? (
        <p>Nothing yet.</p>
      ) : (
        <ul>
          {state.items.map((item) => (
            <li key={item.id}>
              <p className="said">{input(item)}</p>
              <p>{item.result}</p>
              <p>
                <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
                {item.status !== "ok" && ` (${item.status})`}
              </p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

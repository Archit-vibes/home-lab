import type { Reminder } from "./api";

export interface RemindersViewProps {
  items: readonly Reminder[] | null;
  /** Spoken on locked pages; null until known. */
  locked: boolean | null;
  message: string | null;
  onCancel: (id: number) => void;
  onLocked: (on: boolean) => void;
}

export function RemindersView({ items, locked, message, onCancel, onLocked }: RemindersViewProps) {
  return (
    <>
      {message && <p role="status">{message}</p>}
      {items === null ? (
        !message && <p>Loading...</p>
      ) : items.length === 0 ? (
        <p>No reminders coming.</p>
      ) : (
        <ul>
          {items.map((item) => (
            <li key={item.id}>
              <p>{item.text}</p>
              <time dateTime={item.due_at}>{new Date(item.due_at).toLocaleString()}</time>{" "}
              <button
                type="button"
                aria-label={`Cancel ${item.text}`}
                onClick={() => {
                  onCancel(item.id);
                }}
              >
                Cancel
              </button>
            </li>
          ))}
        </ul>
      )}
      {locked !== null && (
        <label>
          <input
            type="checkbox"
            checked={locked}
            onChange={(event) => {
              onLocked(event.target.checked);
            }}
          />{" "}
          Say reminders aloud on locked pages (all devices)
        </label>
      )}
    </>
  );
}

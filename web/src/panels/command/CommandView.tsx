import type { ConnectionState } from "../../api/socket";
import type { Answer } from "../../api/types";
import type { ConversationState } from "./conversation";

const CONNECTION: Record<ConnectionState, string | null> = {
  open: null,
  connecting: "Connecting...",
  lost: "Can't reach Jarvis. Reconnecting...",
  busy: "Jarvis is busy. Trying again in 10 seconds.",
  locked: "Locked.",
};

export interface CommandViewProps {
  state: ConversationState;
  onDraft: (draft: string) => void;
  onSubmit: () => void;
  onAnswer: (answer: Answer) => void;
}

// An entry with no reply yet has just been sent: go to the end, however far up the list was scrolled.
// The reversed column counts its scroll position from that end.
const toEnd = (entry: HTMLLIElement | null) => {
  const list = entry?.closest(".replies");
  if (list) list.scrollTop = 0;
};

export function CommandView({ state, onDraft, onSubmit, onAnswer }: CommandViewProps) {
  const offline = state.connection !== "open";
  return (
    <div className="command">
      <p role="status">{state.notice ?? CONNECTION[state.connection]}</p>
      {/* Scrolls by itself, from the bottom, so the box and the buttons below stay on the screen. */}
      <div className="replies">
        <ol aria-label="Replies" aria-live="polite">
          {state.entries.map((entry) => (
            <li key={entry.id} ref={entry.reply === null ? toEnd : undefined}>
              {entry.command && <p className="said">{entry.command}</p>}
              <p>{entry.reply ?? "..."}</p>
              {entry.link && (
                <a className="open" href={entry.link.url} target="_blank" rel="noopener noreferrer">
                  {entry.link.label}
                </a>
              )}
            </li>
          ))}
        </ol>
      </div>
      {state.confirm && (
        <div role="group" aria-label="Confirm">
          <button type="button" disabled={offline} onClick={() => { onAnswer("yes"); }}>
            Yes
          </button>
          <button type="button" disabled={offline} onClick={() => { onAnswer("no"); }}>
            No
          </button>
        </div>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
      >
        <input
          type="text"
          aria-label="Command"
          autoComplete="off"
          enterKeyHint="send"
          value={state.draft}
          onChange={(event) => { onDraft(event.target.value); }}
        />
        <button type="submit" disabled={offline}>
          Send
        </button>
      </form>
    </div>
  );
}

// The state of the command panel. It lives outside the component, so replies and the typed text
// stay while another screen is shown.
import { newId, type ConnectionState, type JarvisSocket, type SocketEvent } from "../../api/socket";
import type { Answer, PendingConfirm } from "../../api/types";

export const NO_REPLY = "The connection was lost before a reply. This may or may not have run.";
export const NOT_SENT = "Not sent: there is no connection. Try again when it is back.";

export interface Entry {
  id: string;
  command: string;
  /** Null while waiting. */
  reply: string | null;
}

export interface ConversationState {
  entries: readonly Entry[];
  draft: string;
  confirm: PendingConfirm | null;
  connection: ConnectionState;
  notice: string | null;
}

export type ConversationSocket = Pick<JarvisSocket, "state" | "subscribe" | "sendText" | "sendConfirm">;

export function createConversation(socket: ConversationSocket) {
  let state: ConversationState = { entries: [], draft: "", confirm: null, connection: socket.state, notice: null };
  let expiry: ReturnType<typeof setTimeout> | undefined;
  const listeners = new Set<() => void>();
  // The place in `entries`, which is in the order sent, of the newest input that has had a say on the question.
  let newest = 0;

  const update = (change: Partial<ConversationState>) => {
    state = { ...state, ...change };
    for (const listener of listeners) listener();
  };

  const setConfirm = (confirm: PendingConfirm | null) => {
    clearTimeout(expiry);
    if (confirm) {
      // Only if it is in the future here: with a wrong phone clock the server still decides.
      const left = Date.parse(confirm.expires_at) - Date.now();
      if (left > 0) {
        expiry = setTimeout(() => {
          update({ confirm: null });
        }, left);
      }
    }
    update({ confirm });
  };

  const setReply = (id: string, command: string, reply: string) => {
    const known = state.entries.some((entry) => entry.id === id);
    update({
      entries: known
        ? state.entries.map((entry) => (entry.id === id ? { ...entry, reply } : entry))
        : [...state.entries, { id, command, reply }],
    });
  };

  const onEvent = (event: SocketEvent) => {
    switch (event.type) {
      case "state":
        update({
          connection: event.state,
          notice: event.state === "open" ? null : state.notice,
          entries:
            event.state === "open"
              ? state.entries
              : state.entries.map((entry) => (entry.reply === null ? { ...entry, reply: NO_REPLY } : entry)),
        });
        break;
      case "result":
        setReply(event.id, event.result.heard ?? "", event.result.reply);
        // A rejected clip never reaches the pipeline, so a pending question stays.
        if (event.result.confirm || event.result.status !== "rejected") {
          // A late reply to an older input says nothing about the question the server now holds.
          const place = state.entries.findIndex((entry) => entry.id === event.id);
          if (place >= newest) {
            newest = place;
            setConfirm(event.result.confirm);
          }
        }
        break;
      case "error":
        setReply(event.id, "", event.message);
        break;
    }
  };
  socket.subscribe(onEvent);

  return {
    get: () => state,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    setDraft: (draft: string) => {
      update({ draft });
    },
    /** Sends the typed text. If it can't go out, it stays in the box. */
    submit: () => {
      const text = state.draft;
      if (!text.trim()) return;
      const id = newId();
      if (!socket.sendText(id, text)) {
        update({ notice: NOT_SENT });
        return;
      }
      // Any input answers or cancels a pending question.
      newest = state.entries.length;
      setConfirm(null);
      update({ draft: "", notice: null, entries: [...state.entries, { id, command: text, reply: null }] });
    },
    answer: (answer: Answer) => {
      const confirm = state.confirm;
      if (!confirm) return;
      const id = newId();
      if (!socket.sendConfirm(id, confirm.id, answer)) {
        update({ notice: NOT_SENT });
        return;
      }
      newest = state.entries.length;
      setConfirm(null);
      const command = answer === "yes" ? "Yes" : "No";
      update({ notice: null, entries: [...state.entries, { id, command, reply: null }] });
    },
  };
}

export type Conversation = ReturnType<typeof createConversation>;

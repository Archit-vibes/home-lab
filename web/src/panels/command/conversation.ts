// The state of the command panel. It lives outside the component, so replies and the typed text
// stay while another screen is shown.
import { newId, type ConnectionState, type JarvisSocket, type SocketEvent } from "../../api/socket";
import type { Answer, PageLink, PendingConfirm } from "../../api/types";

export const NO_REPLY = "The connection was lost before a reply. This may or may not have run.";
export const NOT_SENT = "Not sent: there is no connection. Try again when it is back.";
export const BLOCKED = "Your browser blocked the new tab. Use the button, or allow pop-ups for this page.";
/** A spoken command until its words are known. */
export const SPOKEN = "Spoken command";
export const ASK_AGAIN = "The connection was lost, so the question was dropped. Ask again if you still want it.";

export interface Entry {
  id: string;
  command: string;
  /** Null while waiting. */
  reply: string | null;
  link?: PageLink;
}

export interface ConversationState {
  entries: readonly Entry[];
  draft: string;
  confirm: PendingConfirm | null;
  connection: ConnectionState;
  notice: string | null;
}

export type ConversationSocket = Pick<JarvisSocket, "state" | "subscribe" | "sendText" | "sendConfirm">;

/** `onInput` is told the id of every input sent, `openPage` the page a reply has just brought. It says whether the page opened. */
export function createConversation(
  socket: ConversationSocket,
  onInput: (id: string) => void = () => undefined,
  openPage: (url: string) => boolean = () => true,
) {
  let state: ConversationState = { entries: [], draft: "", confirm: null, connection: socket.state, notice: null };
  let expiry: ReturnType<typeof setTimeout> | undefined;
  const listeners = new Set<() => void>();
  // Where each input stands in the order the server is given them. A recording is given at `clip.end`, so it
  // moves behind what was sent while it was being made (D-068).
  const places = new Map<string, number>();
  let last = 0;
  const give = (id: string) => {
    last += 1;
    places.set(id, last);
    return last;
  };
  const placeOf = (id: string) => places.get(id) ?? -1;
  /** The inputs at `place` or after it. */
  const since = (place: number) => state.entries.filter((entry) => placeOf(entry.id) >= place);
  // The place of the newest input that has had a say on the question.
  let newest = 0;
  // Whether the question's expiry could be trusted when it arrived, so that it has a timer.
  let timed = false;
  // The entry that asked each question, by the question's id.
  const askers = new Map<string, string>();
  // The inputs that were a yes or a no.
  const answers = new Set<string>();
  // The question hidden by an input that has had no reply yet, and that input's place in `entries`.
  let hidden: { confirm: PendingConfirm; timed: boolean; place: number } | null = null;
  // The inputs that were recordings, and those of them that ran nothing, which leave a question as it was.
  const clips = new Set<string>();
  const inert = new Set<string>();

  const update = (change: Partial<ConversationState>) => {
    state = { ...state, ...change };
    for (const listener of listeners) listener();
  };

  const setConfirm = (confirm: PendingConfirm | null) => {
    clearTimeout(expiry);
    timed = false;
    if (confirm) {
      // Only if it is in the future here: with a wrong phone clock the server still decides.
      const left = Date.parse(confirm.expires_at) - Date.now();
      if (left > 0) {
        timed = true;
        expiry = setTimeout(() => {
          update({ confirm: null });
        }, left);
      }
    }
    // Yes and No sit under the list, so the entry that asked goes to its end (BL-49).
    const asker = confirm && askers.get(confirm.id);
    const entries = asker
      ? [...state.entries.filter((entry) => entry.id !== asker), ...state.entries.filter((entry) => entry.id === asker)]
      : state.entries;
    update({ confirm, entries });
  };

  // A question went with the lost connection: said, once there is one to ask it again on, until the next input.
  let lost = false;

  /** Every input answers or cancels a pending question, so it is hidden as soon as one is given. */
  const hideConfirm = (id: string) => {
    newest = give(id);
    lost = false;
    if (state.confirm) hidden = { confirm: state.confirm, timed, place: newest };
    setConfirm(null);
  };

  /** The reply to the input that hid the question, or to a later one, shows that the server has had it. */
  const replied = (place: number) => {
    if (hidden && place >= hidden.place) hidden = null;
  };

  /** The question that recordings hid comes back, unless it has expired. */
  const showHidden = () => {
    if (!hidden) return;
    const { confirm, timed: expires } = hidden;
    hidden = null;
    if (!expires || Date.parse(confirm.expires_at) > Date.now()) setConfirm(confirm);
  };

  /** A clip that was refused or rejected: the question is still there if nothing else was sent since it was hidden. */
  const ranNothing = (id: string) => {
    inert.add(id);
    if (hidden && since(hidden.place).every((entry) => inert.has(entry.id))) showHidden();
  };

  const setReply = (id: string, command: string, reply: string, link?: PageLink) => {
    const known = state.entries.some((entry) => entry.id === id);
    update({
      entries: known
        ? state.entries.map((entry) =>
            entry.id === id
              ? { ...entry, command: entry.command === SPOKEN && command ? command : entry.command, reply, link }
              : entry,
          )
        : [...state.entries, { id, command, reply, link }],
    });
  };

  const onEvent = (event: SocketEvent) => {
    switch (event.type) {
      case "state":
        update({
          connection: event.state,
          // Nothing may cover what the connection is doing.
          notice: event.state === "open" && lost ? ASK_AGAIN : null,
          entries:
            event.state === "open"
              ? state.entries
              : state.entries.map((entry) => (entry.reply === null ? { ...entry, reply: NO_REPLY } : entry)),
        });
        if (event.state !== "open") {
          // The server drops a question with its connection (D-064), so no button may offer it.
          // Not after a yes or no: it may have run, and asking again would do it twice (TF-13).
          const open = hidden !== null && !since(hidden.place).some((entry) => answers.has(entry.id));
          lost = event.state !== "locked" && (lost || state.confirm !== null || open);
          hidden = null;
          setConfirm(null);
        }
        break;
      case "result":
        setReply(event.id, event.result.heard ?? "", event.result.reply, event.result.link);
        if (event.result.link && !openPage(event.result.link.url)) update({ notice: BLOCKED });
        if (event.result.confirm) askers.set(event.result.confirm.id, event.id);
        // An id that was not sent from here counts as the newest input.
        if (!places.has(event.id)) give(event.id);
        // A rejected clip never reaches the pipeline, so a pending question stays.
        if (event.result.confirm || event.result.status !== "rejected") {
          // A late reply to an older input says nothing about the question the server now holds.
          const place = placeOf(event.id);
          replied(place);
          if (place >= newest) {
            newest = place;
            setConfirm(event.result.confirm);
          } else if (event.result.confirm && since(place + 1).every((entry) => clips.has(entry.id))) {
            // Only recordings were sent since: unless one of them runs, the server holds this question.
            const { confirm } = event.result;
            hidden = { confirm, timed: Date.parse(confirm.expires_at) > Date.now(), place: place + 1 };
          }
        }
        if (clips.has(event.id) && event.result.status === "rejected") ranNothing(event.id);
        else if (hidden && since(hidden.place).every((entry) => inert.has(entry.id))) showHidden();
        break;
      case "error": {
        // An unknown id is not an input sent from here: -1 leaves the hidden question alone.
        const place = placeOf(event.id);
        setReply(event.id, "", event.message);
        // A refused recording never ran. A refused text or tap cancels the question all the same.
        if (clips.has(event.id)) ranNothing(event.id);
        else replied(place);
        break;
      }
    }
  };
  socket.subscribe(onEvent);

  return {
    get: () => state,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    /** Text that answers no input. It goes above a pending question's entry, which stays by its buttons. */
    announce: (reply: string) => {
      const entries = [...state.entries];
      entries.splice(state.confirm ? -1 : entries.length, 0, { id: newId(), command: "", reply });
      update({ entries });
    },
    setDraft: (draft: string) => {
      update({ draft });
    },
    /** Sends the typed text. If it can't go out, it stays in the box. */
    submit: () => {
      const text = state.draft;
      if (!text.trim()) return;
      const id = newId();
      if (!socket.sendText(id, text, state.confirm?.id)) {
        update({ notice: NOT_SENT });
        return;
      }
      hideConfirm(id);
      if (/^(yes|no)\W*$/i.test(text.trim())) answers.add(id);
      update({ draft: "", notice: null, entries: [...state.entries, { id, command: text, reply: null }] });
      onInput(id);
    },
    answer: (answer: Answer) => {
      const confirm = state.confirm;
      if (!confirm) return;
      const id = newId();
      if (!socket.sendConfirm(id, confirm.id, answer)) {
        update({ notice: NOT_SENT });
        return;
      }
      hideConfirm(id);
      answers.add(id);
      const command = answer === "yes" ? "Yes" : "No";
      update({ notice: null, entries: [...state.entries, { id, command, reply: null }] });
      onInput(id);
    },
    /** The id of the question on the screen. */
    shown: () => state.confirm?.id,
    /** Call when `clip.start` has been sent, so the entry takes its place in the list. */
    startClip: (id: string) => {
      hideConfirm(id);
      clips.add(id);
      update({ notice: null, entries: [...state.entries, { id, command: SPOKEN, reply: null }] });
      onInput(id);
    },
    /** Call when `clip.end` has been sent: the recording is the newest input from now. */
    endClip: (id: string) => {
      hideConfirm(id);
    },
    /** The recording was given up before `clip.end`, so the server ran nothing. */
    dropClip: (id: string, reason: string) => {
      setReply(id, SPOKEN, reason);
      ranNothing(id);
    },
  };
}

export type Conversation = ReturnType<typeof createConversation>;

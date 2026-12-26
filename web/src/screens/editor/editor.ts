// What the editor screen holds, and what its buttons do.
import type { Action, Change, Command, EditorApi, Saved } from "./api";

export interface EditorState {
  /** Null until the first read. */
  commands: Command[] | null;
  actions: Action[];
  error: string | null;
  warning: string | null;
}

const message = (error: unknown): string => (error instanceof Error ? error.message : "That did not work.");

export function createEditor(api: EditorApi) {
  let state: EditorState = { commands: null, actions: [], error: null, warning: null };
  const listeners = new Set<() => void>();
  const set = (changes: Partial<EditorState>) => {
    state = { ...state, ...changes };
    for (const listener of listeners) listener();
  };

  const load = async (): Promise<void> => {
    try {
      const [commands, actions] = await Promise.all([api.commands(), api.actions()]);
      set({ commands, actions });
    } catch (error) {
      set({ error: message(error) });
    }
  };

  /** True when the server took it. The list is read again either way. */
  const write = async (work: () => Promise<Saved | null>): Promise<boolean> => {
    set({ error: null, warning: null });
    let done = false;
    try {
      const saved = await work();
      done = true;
      set({ warning: saved?.warning ?? null });
    } catch (error) {
      set({ error: message(error) });
    }
    await load();
    return done;
  };

  return {
    get: () => state,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    /** Read afresh, as when the screen is opened: old messages are dropped. */
    open: () => {
      set({ error: null, warning: null });
      return load();
    },
    add: (phrase: string, action: string) => {
      const [skill = "", name = ""] = action.split(".");
      return write(() => api.add(phrase, skill, name));
    },
    change: (id: number, change: Change) => write(() => api.change(id, change)),
    remove: (id: number) =>
      write(async () => {
        await api.remove(id);
        return null;
      }),
  };
}

export type Editor = ReturnType<typeof createEditor>;

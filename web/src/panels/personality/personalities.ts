// Which personality is active. The server holds the answer: it is read each time the connection opens and
// whenever a reply comes from someone else than the one shown.
import type { JarvisSocket } from "../../api/socket";
import type { Personalities, Personality, PersonalityApi } from "./api";

export interface PersonalityState {
  /** Empty until the server has said. */
  items: readonly Personality[];
  active: string;
  /** A switch is on its way. */
  busy: boolean;
  error: string | null;
}

export const activeOf = ({ items, active }: PersonalityState): Personality | undefined =>
  items.find((item) => item.id === active);

export function createPersonalities(socket: Pick<JarvisSocket, "subscribe">, api: PersonalityApi) {
  let state: PersonalityState = { items: [], active: "", busy: false, error: null };
  const listeners = new Set<() => void>();
  // Only the latest read or switch is shown.
  let latest = 0;

  const update = (change: Partial<PersonalityState>) => {
    state = { ...state, ...change };
    for (const listener of listeners) listener();
  };
  const reason = (error: unknown) => (error instanceof Error ? error.message : "That did not work.");

  const load = async () => {
    const mine = ++latest;
    try {
      const read: Personalities = await api.list();
      if (mine === latest) update({ items: read.items, active: read.active, error: null });
    } catch (error) {
      if (mine === latest) update({ error: reason(error) });
    }
  };

  socket.subscribe((event) => {
    if (event.type === "state" && event.state === "open") void load();
    else if (event.type === "result" && event.result.personality !== state.active) void load();
  });

  return {
    get: () => state,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    select: async (id: string) => {
      if (state.busy || id === state.active) return;
      latest++;
      update({ busy: true, error: null });
      try {
        const { active } = await api.setActive(id);
        latest++; // a read begun before the switch was saved may still say the old one
        update({ active, busy: false });
      } catch (error) {
        update({ busy: false, error: reason(error) });
        await load();
      }
    },
  };
}

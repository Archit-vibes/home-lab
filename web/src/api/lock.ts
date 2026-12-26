// Whether the server has locked us out. The client and the socket set it; the unlock screen clears it.

export interface Lock {
  get: () => boolean;
  set: (locked: boolean) => void;
  subscribe: (listener: () => void) => () => void;
}

export function createLock(): Lock {
  let locked = false;
  const listeners = new Set<() => void>();
  return {
    get: () => locked,
    set: (next) => {
      if (next === locked) return;
      locked = next;
      for (const listener of listeners) listener();
    },
    subscribe: (listener) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
  };
}

export const lock = createLock();

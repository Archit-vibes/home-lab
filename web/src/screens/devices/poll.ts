// Reads something now and again a while after each answer, so two reads are never on the way at once.

export type Loaded<T> = { value: T } | { error: string } | null;

export const EVERY_MS = 5000;

export interface Poll {
  /** Read now, without waiting; an older read that is still out is ignored. */
  refresh: () => void;
  stop: () => void;
}

export function poll<T>(load: () => Promise<T>, show: (result: Loaded<T>) => void, every = EVERY_MS): Poll {
  let latest = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  const read = () => {
    if (stopped) return;
    clearTimeout(timer);
    const mine = ++latest;
    const done = (result: Loaded<T>) => {
      if (stopped || mine !== latest) return;
      show(result);
      timer = setTimeout(read, every);
    };
    load().then(
      (value) => {
        done({ value });
      },
      (error: unknown) => {
        done({ error: error instanceof Error ? error.message : "The devices could not be read." });
      },
    );
  };
  read();
  return {
    refresh: read,
    stop: () => {
      stopped = true;
      clearTimeout(timer);
    },
  };
}

// Reads the stats every few seconds and keeps the last minutes of them.
import type { Stats } from "./api";

export const POLL_MS = 5_000;
export const KEPT = 60; // five minutes

export interface StatsState {
  /** Oldest first. */
  samples: Stats[];
  error: string | null;
}

/** One read at a time, the next POLL_MS after the last has answered. Returns how to stop. */
export function pollStats(load: () => Promise<Stats>, show: (state: StatsState) => void): () => void {
  let samples: Stats[] = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  const next = (error: string | null) => {
    if (stopped) return;
    show({ samples, error });
    timer = setTimeout(read, POLL_MS);
  };
  const read = () => {
    load().then(
      (stats) => {
        samples = [...samples, stats].slice(-KEPT);
        next(null);
      },
      (error: unknown) => {
        next(error instanceof Error ? error.message : "The readings could not be read.");
      },
    );
  };
  read();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}

// Keeps a history list current: read when shown, after each reply and each time the server is back.
import type { JarvisSocket } from "../../api/socket";
import type { HistoryItem } from "./api";

export type HistoryState = { items: HistoryItem[] } | { error: string } | null;

/** Only the latest read is shown. Returns how to stop. */
export function watchHistory(
  socket: Pick<JarvisSocket, "subscribe">,
  load: () => Promise<HistoryItem[]>,
  show: (state: HistoryState) => void,
): () => void {
  let latest = 0;
  const read = () => {
    const mine = ++latest;
    load().then(
      (items) => {
        if (mine === latest) show({ items });
      },
      (error: unknown) => {
        if (mine === latest) show({ error: error instanceof Error ? error.message : "History could not be read." });
      },
    );
  };
  const unsubscribe = socket.subscribe((event) => {
    if (event.type === "result" || (event.type === "state" && event.state === "open")) read();
  });
  read();
  return () => {
    latest++;
    unsubscribe();
  };
}

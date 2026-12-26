// Keeps a history list current: read when shown, after each reply and each time the server is back.
import type { JarvisSocket } from "../../api/socket";
import type { HistoryItem } from "./api";

/** `error` beside `items`: why the list shown may be out of date. */
export type HistoryState = { items: HistoryItem[]; error?: string } | { error: string } | null;

/** Only the latest read is shown. Returns how to stop. */
export function watchHistory(
  socket: Pick<JarvisSocket, "subscribe">,
  load: () => Promise<HistoryItem[]>,
  show: (state: HistoryState) => void,
): () => void {
  let latest = 0;
  let items: HistoryItem[] | null = null;
  // A list already shown stays, with the reason beside it (TF-09).
  const fail = (error: string) => {
    show(items ? { items, error } : { error });
  };
  const read = () => {
    const mine = ++latest;
    load().then(
      (read) => {
        if (mine !== latest) return;
        items = read;
        show({ items });
      },
      (error: unknown) => {
        if (mine === latest) fail(error instanceof Error ? error.message : "History could not be read.");
      },
    );
  };
  const unsubscribe = socket.subscribe((event) => {
    if (event.type === "result" || (event.type === "state" && event.state === "open")) read();
    else if (event.type === "state" && event.state === "busy") {
      latest++;
      fail("Jarvis is busy.");
    }
  });
  read();
  return () => {
    latest++;
    unsubscribe();
  };
}

// Keeps the notes screen current: read when it opens, and again each time the server is back.
import type { JarvisSocket } from "../../api/socket";
import type { Note } from "./api";
import type { NotesState } from "./NotesView";

/** Reads the notes now and on each new connection; only the latest read is shown. Returns how to stop. */
export function watchNotes(
  socket: Pick<JarvisSocket, "subscribe">,
  load: () => Promise<Note[]>,
  show: (state: NotesState) => void,
): () => void {
  let latest = 0;
  const read = () => {
    const mine = ++latest;
    load().then(
      (notes) => {
        if (mine === latest) show({ notes });
      },
      (error: unknown) => {
        if (mine === latest) show({ error: error instanceof Error ? error.message : "The notes could not be read." });
      },
    );
  };
  const unsubscribe = socket.subscribe((event) => {
    if (event.type === "state" && event.state === "open") read();
  });
  read();
  return () => {
    latest++;
    unsubscribe();
  };
}

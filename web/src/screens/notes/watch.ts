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
  let notes: Note[] | null = null;
  // A list already shown stays, with the reason beside it (TF-09).
  const fail = (error: string) => {
    show(notes ? { notes, error } : { error });
  };
  const read = () => {
    const mine = ++latest;
    load().then(
      (read) => {
        if (mine !== latest) return;
        notes = read;
        show({ notes });
      },
      (error: unknown) => {
        if (mine === latest) fail(error instanceof Error ? error.message : "The notes could not be read.");
      },
    );
  };
  const unsubscribe = socket.subscribe((event) => {
    if (event.type !== "state") return;
    if (event.state === "open") read();
    else if (event.state === "busy") {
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

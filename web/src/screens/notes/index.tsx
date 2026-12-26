import { useEffect, useState } from "react";
import type { ScreenDef } from "../../registry";
import { listNotes } from "./api";
import { NotesView, type NotesState } from "./NotesView";

function Notes() {
  const [state, setState] = useState<NotesState>(null);
  useEffect(() => {
    let shown = true;
    listNotes().then(
      (notes) => {
        if (shown) setState({ notes });
      },
      (error: unknown) => {
        if (shown) setState({ error: error instanceof Error ? error.message : "The notes could not be read." });
      },
    );
    return () => {
      shown = false;
    };
  }, []);
  return <NotesView state={state} />;
}

export default { id: "notes", title: "Notes", order: 30, component: Notes } satisfies ScreenDef;

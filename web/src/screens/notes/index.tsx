import { useEffect, useState } from "react";
import { socket } from "../../api/socket";
import type { ScreenDef } from "../../registry";
import { listNotes } from "./api";
import { NotesView, type NotesState } from "./NotesView";
import { watchNotes } from "./watch";

function Notes() {
  const [state, setState] = useState<NotesState>(null);
  useEffect(() => watchNotes(socket, listNotes, setState), []);
  return <NotesView state={state} />;
}

export default { id: "notes", title: "Notes", order: 30, component: Notes } satisfies ScreenDef;

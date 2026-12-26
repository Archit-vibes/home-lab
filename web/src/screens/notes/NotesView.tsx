import type { Note } from "./api";

export type NotesState = { notes: Note[] } | { error: string } | null;

export function NotesView({ state }: { state: NotesState }) {
  if (!state) return <p>Loading...</p>;
  if ("error" in state) return <p role="alert">{state.error}</p>;
  const { notes } = state;
  if (notes.length === 0) return <p>No notes yet.</p>;
  return (
    <>
      <p>{notes.length === 1 ? "1 note" : `${String(notes.length)} notes`}</p>
      <ul className="notes">
        {notes.map((note) => (
          <li key={note.id}>
            <p>{note.text}</p>
            <time dateTime={note.created_at}>{new Date(note.created_at).toLocaleString()}</time>
          </li>
        ))}
      </ul>
    </>
  );
}

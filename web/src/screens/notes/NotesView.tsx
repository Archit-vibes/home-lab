import type { Note } from "./api";

/** `error` beside `notes`: why the list shown may be out of date. */
export type NotesState = { notes: Note[]; error?: string } | { error: string } | null;

export function NotesView({ state }: { state: NotesState }) {
  if (!state) return <p>Loading...</p>;
  if (!("notes" in state)) return <p role="alert">{state.error}</p>;
  const { notes, error } = state;
  const alert = error && <p role="alert">{error}</p>;
  if (notes.length === 0)
    return (
      <>
        {alert}
        <p>No notes yet.</p>
      </>
    );
  return (
    <>
      {alert}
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

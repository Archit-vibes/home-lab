// The notes skill's route (docs/contracts.md section 7).
import { request, type ClientDeps } from "../../api/client";

export interface Note {
  id: number;
  text: string;
  created_at: string;
}

/** All notes, newest first. */
export async function listNotes(deps?: ClientDeps): Promise<Note[]> {
  return (await request<{ items: Note[] }>("/api/skills/notes/items", {}, deps)).items;
}

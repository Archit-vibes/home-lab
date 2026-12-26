// The editor routes (docs/contracts.md section 7).
import { request, type ClientDeps } from "../../api/client";

export interface Command {
  id: number;
  phrase: string;
  skill: string;
  action: string;
  enabled: boolean;
  builtin: boolean;
  available: boolean;
}

export interface Action {
  skill: string;
  action: string;
  params: string[];
  available: boolean;
  reason: string | null;
}

export interface Saved {
  item: Command;
  warning: string | null;
}

export interface Change {
  phrase?: string;
  enabled?: boolean;
}

export function editorApi(deps?: ClientDeps) {
  return {
    commands: async () => (await request<{ items: Command[] }>("/api/commands", {}, deps)).items,
    actions: async () => (await request<{ items: Action[] }>("/api/actions", {}, deps)).items,
    add: (phrase: string, skill: string, action: string) =>
      request<Saved>("/api/commands", { method: "POST", json: { phrase, skill, action } }, deps),
    change: (id: number, change: Change) =>
      request<Saved>(`/api/commands/${String(id)}`, { method: "PATCH", json: change }, deps),
    remove: (id: number) => request<unknown>(`/api/commands/${String(id)}`, { method: "DELETE" }, deps),
  };
}

export type EditorApi = ReturnType<typeof editorApi>;

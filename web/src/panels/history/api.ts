// GET /api/history (docs/contracts.md section 7).
import { request, type ClientDeps } from "../../api/client";
import type { CommandStatus } from "../../api/types";

export interface HistoryItem {
  id: number;
  /** Null for events, and where the words are not kept. */
  heard_text: string | null;
  action: string | null;
  result: string;
  status: CommandStatus;
  source: "typed" | "voice" | "event";
  created_at: string;
}

/** Newest first. */
export async function listHistory(limit: number, deps?: ClientDeps): Promise<HistoryItem[]> {
  return (await request<{ items: HistoryItem[] }>(`/api/history?limit=${String(limit)}`, {}, deps)).items;
}

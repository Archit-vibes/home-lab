// GET /api/stats (docs/contracts.md section 7).
import { request, type ClientDeps } from "../../api/client";

export interface Usage {
  used_bytes: number;
  total_bytes: number;
}

export interface Stats {
  cpu_percent: number;
  memory: Usage;
  disk: Usage;
  backup: { at: string; ok: boolean } | null;
}

export const readStats = (deps?: ClientDeps): Promise<Stats> => request("/api/stats", {}, deps);

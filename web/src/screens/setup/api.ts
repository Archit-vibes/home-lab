// The enrolment routes of docs/contracts.md section 7.
import { request, type ClientDeps } from "../../api/client";
import type { ClipSource } from "../../api/types";

export type Kind = "face" | "voice";

export interface Started {
  id: string;
  min: number;
  max: number;
}

export interface Prompts {
  prompts: string[];
  saved: Record<ClipSource, number>;
}

export const startEnrolment = (kind: Kind, pin: string, deps?: ClientDeps): Promise<Started> =>
  request("/api/enroll", { method: "POST", json: { kind, pin } }, deps);

export const sendSample = (id: string, data: Blob, source: ClipSource, deps?: ClientDeps): Promise<{ count: number }> =>
  request(
    `/api/enroll/${id}/sample`,
    { method: "POST", body: data, headers: { "Content-Type": data.type, "X-Source": source } },
    deps,
  );

export const finishEnrolment = (id: string, deps?: ClientDeps): Promise<{ saved: number }> =>
  request(`/api/enroll/${id}/finish`, { method: "POST" }, deps);

export const cancelEnrolment = (id: string, deps?: ClientDeps): Promise<unknown> =>
  request(`/api/enroll/${id}`, { method: "DELETE" }, deps);

export const voicePrompts = (deps?: ClientDeps): Promise<Prompts> => request("/api/enroll/voice/prompts", {}, deps);

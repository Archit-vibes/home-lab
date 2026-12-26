// The unlock routes of docs/contracts.md section 7.
import { request, type ClientDeps } from "../../api/client";
import type { AuthStatus } from "../../api/types";

export interface UnlockStatus extends AuthStatus {
  /** Set when the page must ask for the face or PIN again each time it is opened. */
  reauth_on_load?: boolean;
}

export const unlockStatus = (deps?: ClientDeps): Promise<UnlockStatus> => request("/api/auth/status", {}, deps);

export const unlockWithPin = (pin: string, deps?: ClientDeps): Promise<unknown> =>
  request("/api/auth/pin", { method: "POST", json: { pin } }, deps);

export const unlockWithFace = (photo: Blob, deps?: ClientDeps): Promise<unknown> =>
  request("/api/auth/face", { method: "POST", body: photo, headers: { "Content-Type": "image/jpeg" } }, deps);

export const lockNow = (deps?: ClientDeps): Promise<unknown> => request("/api/auth/lock", { method: "POST" }, deps);

// The routes of the Accounts page (docs/contracts.md section 7). Nothing secret ever comes back.
import { request, type ClientDeps } from "../../api/client";

export interface Account {
  id: string;
  name: string;
  also: string[];
  default: boolean;
  signed_in: boolean;
  /** Its client is in `.env`, so it cannot be removed from the list. */
  from_env: boolean;
}

export interface NewAccount {
  name: string;
  also: string[];
  client_id: string;
  client_secret: string;
}

export interface Change {
  name?: string;
  also?: string[];
  default?: boolean;
}

const ROOT = "/api/skills/google/accounts";
const at = (id: string) => `${ROOT}/${encodeURIComponent(id)}`;

export function accountsApi(deps?: ClientDeps) {
  return {
    list: async () => (await request<{ items: Account[] }>(ROOT, {}, deps)).items,
    add: (account: NewAccount) => request<Account>(ROOT, { method: "POST", json: account }, deps),
    change: (id: string, change: Change) => request<Account>(at(id), { method: "PATCH", json: change }, deps),
    remove: (id: string) => request<unknown>(at(id), { method: "DELETE" }, deps),
    signIn: async (id: string) => (await request<{ url: string }>(`${at(id)}/signin`, { method: "POST" }, deps)).url,
  };
}

export type AccountsApi = ReturnType<typeof accountsApi>;

/** "second, work mail" as a list. */
export const spoken = (text: string): string[] =>
  text
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);

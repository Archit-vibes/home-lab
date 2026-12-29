// The reminders skill's routes and the switch for locked pages (docs/contracts.md section 7).
import { request } from "../../api/client";

export interface Reminder {
  id: number;
  text: string;
  due_at: string;
}

export const listReminders = async () => (await request<{ items: Reminder[] }>("/api/skills/reminders/items")).items;
export const cancelReminder = (id: number) =>
  request<{ message: string }>(`/api/skills/reminders/items/${String(id)}`, { method: "DELETE" });
export const lockedOn = async () => (await request<{ on: boolean }>("/api/notices/locked")).on;
export const setLockedOn = async (on: boolean) =>
  (await request<{ on: boolean }>("/api/notices/locked", { method: "PUT", json: { on } })).on;

// The smart home skill's routes (docs/contracts.md section 7).
import { request, type ClientDeps } from "../../api/client";

export type DeviceState = "on" | "off" | "offline";

export interface Device {
  id: number;
  name: string;
  entity_id: string;
  state: DeviceState;
}

/** A light, switch or fan that Home Assistant has. */
export interface Entity {
  entity_id: string;
  friendly_name: string;
}

const ROOT = "/api/skills/smarthome";

export async function listDevices(deps?: ClientDeps): Promise<Device[]> {
  return (await request<{ items: Device[] }>(`${ROOT}/devices`, {}, deps)).items;
}

export async function listEntities(deps?: ClientDeps): Promise<Entity[]> {
  return (await request<{ items: Entity[] }>(`${ROOT}/entities`, {}, deps)).items;
}

export async function addDevice(name: string, entityId: string, deps?: ClientDeps): Promise<void> {
  await request(`${ROOT}/devices`, { method: "POST", json: { name, entity_id: entityId } }, deps);
}

export async function removeDevice(id: number, deps?: ClientDeps): Promise<void> {
  await request(`${ROOT}/devices/${String(id)}`, { method: "DELETE" }, deps);
}

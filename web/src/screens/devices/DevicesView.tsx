import { useState } from "react";
import type { Device, Entity } from "./api";
import { DeviceList } from "./DeviceList";
import type { Loaded } from "./poll";

export interface DevicesViewProps {
  devices: Loaded<Device[]>;
  entities: Loaded<Entity[]>;
  /** Why the last change was refused. */
  problem?: string;
  /** True when the device was added, so the form can be emptied. */
  onAdd: (name: string, entityId: string) => Promise<boolean>;
  onRemove: (device: Device) => void;
}

export function DevicesView({ devices, entities, problem, onAdd, onRemove }: DevicesViewProps) {
  const [name, setName] = useState("");
  const [picked, setPicked] = useState("");
  const offered = entities && "value" in entities ? entities.value : [];
  const entityId = offered.some((entity) => entity.entity_id === picked) ? picked : (offered[0]?.entity_id ?? "");
  return (
    <div className="devices-screen">
      {problem && <p role="alert">{problem}</p>}
      {!devices && <p>Loading...</p>}
      {devices && "error" in devices && <p role="alert">{devices.error}</p>}
      {devices && "value" in devices && devices.value.length === 0 && <p>No devices yet.</p>}
      {devices && "value" in devices && <DeviceList devices={devices.value} onRemove={onRemove} />}

      <h3>Add a device</h3>
      {entities && "error" in entities && <p role="alert">{entities.error}</p>}
      {entities && "value" in entities && offered.length === 0 && <p>Home Assistant has no lights, plugs or fans.</p>}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void onAdd(name, entityId).then((added) => {
            if (added) setName("");
          });
        }}
      >
        <label>
          Device in Home Assistant
          <select
            value={entityId}
            onChange={(event) => {
              setPicked(event.target.value);
            }}
          >
            {offered.map((entity) => (
              <option key={entity.entity_id} value={entity.entity_id}>
                {entity.friendly_name} ({entity.entity_id})
              </option>
            ))}
          </select>
        </label>
        <label>
          Name to say
          <input
            value={name}
            maxLength={60}
            placeholder="desk light"
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </label>
        <button type="submit" disabled={!entityId || !name.trim()}>
          Add
        </button>
      </form>
    </div>
  );
}

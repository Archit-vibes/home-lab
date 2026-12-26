import type { Device } from "./api";

/** Linked devices and their state; with `onRemove`, each can be removed. */
export function DeviceList({ devices, onRemove }: { devices: Device[]; onRemove?: (device: Device) => void }) {
  return (
    <ul className="devices">
      {devices.map((device) => (
        <li key={device.id}>
          <span>
            {device.name}: <strong>{device.state}</strong>
          </span>
          {onRemove && (
            <button
              type="button"
              aria-label={`Remove ${device.name}`}
              onClick={() => {
                onRemove(device);
              }}
            >
              Remove
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}

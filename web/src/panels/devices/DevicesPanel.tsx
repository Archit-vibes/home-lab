import type { Device } from "../../screens/devices/api";
import { DeviceList } from "../../screens/devices/DeviceList";
import type { Loaded } from "../../screens/devices/poll";

export function DevicesPanel({ devices }: { devices: Loaded<Device[]> }) {
  return (
    <>
      <h2>Devices</h2>
      {!devices && <p>Loading...</p>}
      {devices && "error" in devices && <p role="alert">{devices.error}</p>}
      {devices && "value" in devices && devices.value.length === 0 && (
        <p>
          No devices yet. <a href="#devices">Add one</a>.
        </p>
      )}
      {devices && "value" in devices && <DeviceList devices={devices.value} />}
    </>
  );
}

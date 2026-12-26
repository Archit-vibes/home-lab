import { useEffect, useState } from "react";
import type { PanelDef } from "../../registry";
import { listDevices, type Device } from "../../screens/devices/api";
import { poll, type Loaded } from "../../screens/devices/poll";
import "../../screens/devices/devices.css";
import { DevicesPanel } from "./DevicesPanel";

function Panel() {
  const [devices, setDevices] = useState<Loaded<Device[]>>(null);
  useEffect(() => poll(() => listDevices(), setDevices).stop, []);
  return <DevicesPanel devices={devices} />;
}

export default { id: "devices", title: "Devices", order: 30, component: Panel } satisfies PanelDef;

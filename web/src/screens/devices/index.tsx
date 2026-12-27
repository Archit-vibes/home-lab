import { useEffect, useRef, useState } from "react";
import type { ScreenDef } from "../../registry";
import { change } from "./actions";
import { addDevice, listDevices, listEntities, removeDevice, type Device, type Entity } from "./api";
import { DevicesView } from "./DevicesView";
import { poll, type Loaded, type Poll } from "./poll";
import "./devices.css";

function Devices() {
  const [devices, setDevices] = useState<Loaded<Device[]>>(null);
  const [entities, setEntities] = useState<Loaded<Entity[]>>(null);
  const [problem, setProblem] = useState("");
  const list = useRef<Poll | null>(null);
  useEffect(() => {
    const states = poll(() => listDevices(), setDevices);
    // Read again now and then: a device added to Home Assistant appears without a reload.
    const offered = poll(() => listEntities(), setEntities, 30_000);
    list.current = states;
    return () => {
      states.stop();
      offered.stop();
    };
  }, []);
  const refresh = () => {
    list.current?.refresh();
  };
  return (
    <DevicesView
      devices={devices}
      entities={entities}
      problem={problem}
      onAdd={(name, entityId) => change(() => addDevice(name, entityId), refresh, setProblem)}
      onRemove={(device) => {
        void change(() => removeDevice(device.id), refresh, setProblem);
      }}
    />
  );
}

export default { id: "devices", title: "Devices", order: 30, component: Devices } satisfies ScreenDef;

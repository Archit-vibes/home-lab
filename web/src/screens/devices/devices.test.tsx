import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createLock } from "../../api/lock";
import { DevicesPanel } from "../../panels/devices/DevicesPanel";
import { change } from "./actions";
import { addDevice, listDevices, listEntities, removeDevice, type Device } from "./api";
import { DevicesView, type DevicesViewProps } from "./DevicesView";
import { poll } from "./poll";

const device = (id: number, name: string, state: Device["state"]) => ({ id, name, entity_id: "light.x", state });

const answering = (body: unknown, status = 200) =>
  vi.fn<typeof fetch>(() => Promise.resolve(new Response(JSON.stringify(body), { status })));

describe("routes", () => {
  it("reads devices and entities", async () => {
    const fetch = answering({ items: [1] });
    await expect(listDevices({ fetch, lock: createLock() })).resolves.toEqual([1]);
    await expect(listEntities({ fetch: answering({ items: [2] }), lock: createLock() })).resolves.toEqual([2]);
    expect(fetch).toHaveBeenCalledWith("/api/skills/smarthome/devices", expect.objectContaining({ method: "GET" }));
  });

  it("adds and removes", async () => {
    const fetch = answering({});
    const deps = { fetch, lock: createLock() };
    await addDevice("lamp", "light.x", deps);
    await removeDevice(3, deps);
    expect(fetch).toHaveBeenNthCalledWith(
      1,
      "/api/skills/smarthome/devices",
      expect.objectContaining({ method: "POST", body: '{"name":"lamp","entity_id":"light.x"}' }),
    );
    expect(fetch).toHaveBeenNthCalledWith(
      2,
      "/api/skills/smarthome/devices/3",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("gives the server's words on a refusal", async () => {
    const fetch = answering({ error: { code: "conflict", message: "Another device already has that name." } }, 409);
    await expect(addDevice("lamp", "light.x", { fetch, lock: createLock() })).rejects.toThrow("already has that name");
  });
});

describe("change", () => {
  it("reads the list again after a change", async () => {
    const refresh = vi.fn();
    const tell = vi.fn();
    await expect(change(() => Promise.resolve(), refresh, tell)).resolves.toBe(true);
    expect(refresh).toHaveBeenCalledOnce();
    expect(tell).toHaveBeenCalledWith("");
  });

  it("shows why a change was refused", async () => {
    const refresh = vi.fn();
    const tell = vi.fn();
    await expect(change(() => Promise.reject(new Error("No.")), refresh, tell)).resolves.toBe(false);
    expect(tell).toHaveBeenLastCalledWith("No.");
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe("poll", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("reads again after each answer until stopped", async () => {
    const show = vi.fn();
    const load = vi.fn(() => Promise.resolve("a"));
    const reader = poll(load, show, 5000);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(load).toHaveBeenCalledTimes(3);
    expect(show).toHaveBeenLastCalledWith({ value: "a" });
    reader.stop();
    await vi.advanceTimersByTimeAsync(10_000);
    reader.refresh();
    expect(load).toHaveBeenCalledTimes(3);
  });

  it("keeps going after a failure", async () => {
    const show = vi.fn();
    const load = vi.fn().mockRejectedValueOnce(new Error("Down.")).mockResolvedValue("up");
    poll(load, show, 5000);
    await vi.advanceTimersByTimeAsync(0);
    expect(show).toHaveBeenLastCalledWith({ error: "Down." });
    await vi.advanceTimersByTimeAsync(5000);
    expect(show).toHaveBeenLastCalledWith({ value: "up" });
  });

  it("does not start a second read while one is out", async () => {
    const load = vi.fn(() => new Promise<string>(() => undefined));
    poll(load, vi.fn(), 5000);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(load).toHaveBeenCalledOnce();
  });

  it("ignores a read that a newer one has passed", async () => {
    let finishOld: (value: string) => void = () => undefined;
    const load = vi
      .fn()
      .mockImplementationOnce(() => new Promise<string>((resolve) => (finishOld = resolve)))
      .mockResolvedValue("new");
    const show = vi.fn();
    poll(load, show, 5000).refresh();
    await vi.advanceTimersByTimeAsync(0);
    finishOld("old");
    await vi.advanceTimersByTimeAsync(0);
    expect(show.mock.calls).toEqual([[{ value: "new" }]]);
  });
});

const view = (props: Partial<DevicesViewProps>) =>
  renderToStaticMarkup(
    <DevicesView devices={null} entities={null} onAdd={() => Promise.resolve(true)} onRemove={vi.fn()} {...props} />,
  );

describe("DevicesView", () => {
  it("lists devices with their state and a remove button, and offers what Home Assistant has", () => {
    const page = view({
      devices: { value: [device(1, "desk light", "on"), device(2, "fan plug", "offline")] },
      entities: { value: [{ entity_id: "switch.p", friendly_name: "WiZ plug" }] },
    });
    expect(page).toContain("desk light: <strong>on</strong>");
    expect(page).toContain("fan plug: <strong>offline</strong>");
    expect(page).toContain('aria-label="Remove fan plug"');
    expect(page).toContain("WiZ plug (switch.p)");
  });

  it("cannot add without a name", () => {
    expect(view({ entities: { value: [{ entity_id: "switch.p", friendly_name: "P" }] } })).toMatch(/disabled/);
  });

  it("covers loading, empty, refusal and failure", () => {
    expect(view({})).toContain("Loading");
    expect(view({ devices: { value: [] }, entities: { value: [] } })).toContain("No devices yet.");
    expect(view({ entities: { value: [] } })).toContain("no lights, plugs or fans");
    expect(view({ entities: { error: "Home Assistant is offline." } })).toContain("Home Assistant is offline.");
    expect(view({ problem: "Name taken." })).toContain('<p role="alert">Name taken.</p>');
  });

  it("shows HTML in a name as text", () => {
    expect(view({ devices: { value: [device(1, "<b>x</b>", "on")] } })).toContain("&lt;b&gt;x&lt;/b&gt;");
  });
});

describe("DevicesPanel", () => {
  it("shows states without remove buttons", () => {
    const page = renderToStaticMarkup(<DevicesPanel devices={{ value: [device(1, "lamp", "off")] }} />);
    expect(page).toContain("lamp: <strong>off</strong>");
    expect(page).not.toContain("<button");
  });

  it("covers loading, empty and failure", () => {
    expect(renderToStaticMarkup(<DevicesPanel devices={null} />)).toContain("Loading");
    expect(renderToStaticMarkup(<DevicesPanel devices={{ value: [] }} />)).toContain('href="#devices"');
    expect(renderToStaticMarkup(<DevicesPanel devices={{ error: "Down." }} />)).toContain("Down.");
  });
});

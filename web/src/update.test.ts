import { expect, it, vi } from "vitest";
import { reloadOnUpdate } from "./update";

it("loads the page again when the server comes back as another version, unless text would be lost", async () => {
  let listener: (event: { type: string; state?: string }) => void = () => undefined;
  let version = "a";
  let free = false;
  const reload = vi.fn();
  reloadOnUpdate({
    subscribe: (given) => (listener = given),
    version: () => Promise.resolve(version),
    free: () => free,
    reload,
  });
  const open = async () => {
    listener({ type: "state", state: "open" });
    await Promise.resolve();
    await Promise.resolve();
  };
  await open();
  await open();
  version = "b";
  await open();
  expect(reload).not.toHaveBeenCalled();
  free = true;
  await open();
  expect(reload).toHaveBeenCalledTimes(1);
});

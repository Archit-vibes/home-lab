import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ApiError, type ClientDeps } from "../../api/client";
import { createLock } from "../../api/lock";
import { unlockWithFace, unlockWithPin } from "./api";
import { fit, snapshot } from "./camera";
import { lockOnLoad } from "./reload";
import { UnlockView } from "./UnlockView";

const answering = (...answers: [unknown, number][]) => {
  const fetch = vi.fn();
  for (const [body, status] of answers) {
    fetch.mockResolvedValueOnce(new Response(JSON.stringify(body), { status }));
  }
  return { fetch, lock: createLock() } satisfies ClientDeps;
};

const view = (methods: string[] | null, busy = false, message: string | null = null) =>
  renderToStaticMarkup(
    <UnlockView methods={methods} busy={busy} message={message} camera={<video />} onFace={vi.fn()} onPin={vi.fn()} />,
  );

describe("UnlockView", () => {
  it("offers the face and the PIN when both can unlock", () => {
    const page = view(["face", "pin"]);
    expect(page).toContain("Unlock with face");
    expect(page).toContain("<video");
    expect(page).toContain('type="password"');
  });

  it("shows no camera without a stored face", () => {
    const page = view(["pin"]);
    expect(page).not.toContain("Unlock with face");
    expect(page).not.toContain("<video");
  });

  it("says how to set a PIN only once the server has said there is none", () => {
    expect(view([])).toContain("core.auth.set_pin");
    expect(view(null)).not.toContain("core.auth.set_pin");
  });

  it("shows why it did not unlock, to be tried again", () => {
    const page = view(["face", "pin"], false, "I don't recognise that face.");
    expect(page).toContain("recognise that face");
    expect(page).toContain('<button type="button">Unlock with face</button>');
    expect(view(["face"], true)).toContain('<button type="button" disabled="">Unlock with face');
  });
});

describe("unlock requests", () => {
  it("sends the PIN as JSON and the photo as a JPEG body", async () => {
    const deps = answering([{ unlocked: true }, 200], [{ unlocked: true }, 200]);
    await unlockWithPin("123456", deps);
    const photo = new Blob(["x"], { type: "image/jpeg" });
    await unlockWithFace(photo, deps);
    expect(deps.fetch.mock.calls[0]?.[1]).toMatchObject({ method: "POST", body: '{"pin":"123456"}' });
    expect(deps.fetch.mock.calls[1]?.[1]).toMatchObject({ body: photo, headers: { "Content-Type": "image/jpeg" } });
  });

  it("does not take a wrong PIN for a lock", async () => {
    const deps = answering([{ error: { code: "no_match", message: "That PIN is not right." } }, 401]);
    await expect(unlockWithPin("1", deps)).rejects.toThrow(ApiError);
    expect(deps.lock.get()).toBe(false);
  });
});

describe("lockOnLoad", () => {
  const status = (unlocked: boolean, reauth?: boolean) => [{ unlocked, reauth_on_load: reauth }, 200] as [unknown, number];

  it("leaves a live session alone", async () => {
    const deps = answering(status(true));
    await lockOnLoad(deps, deps.lock);
    expect(deps.lock.get()).toBe(false);
    expect(deps.fetch).toHaveBeenCalledTimes(1);
  });

  it("locks without a session", async () => {
    const deps = answering(status(false));
    await lockOnLoad(deps, deps.lock);
    expect(deps.lock.get()).toBe(true);
  });

  it("ends the session when the face is asked for on every opening", async () => {
    const deps = answering(status(true, true), [{ unlocked: false }, 200]);
    await lockOnLoad(deps, deps.lock);
    expect(deps.lock.get()).toBe(true);
    expect(deps.fetch.mock.calls[1]?.[0]).toBe("/api/auth/lock");
  });

  it("does nothing when Jarvis cannot be reached", async () => {
    const deps = { fetch: vi.fn().mockRejectedValue(new Error("offline")), lock: createLock() };
    await lockOnLoad(deps, deps.lock);
    expect(deps.lock.get()).toBe(false);
  });
});

describe("camera", () => {
  it("shrinks a large frame and never enlarges a small one", () => {
    expect(fit(4000, 3000)).toEqual({ width: 1280, height: 960 });
    expect(fit(3000, 4000)).toEqual({ width: 960, height: 1280 });
    expect(fit(640, 480)).toEqual({ width: 640, height: 480 });
  });

  it("refuses to take a photo before the camera shows a picture", async () => {
    vi.stubGlobal("document", { createElement: () => ({ getContext: () => ({}) }) });
    await expect(snapshot({ videoWidth: 0, videoHeight: 0 } as HTMLVideoElement)).rejects.toThrow("not ready");
    vi.unstubAllGlobals();
  });
});

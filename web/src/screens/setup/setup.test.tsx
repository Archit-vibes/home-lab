import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { ClientDeps } from "../../api/client";
import { createLock } from "../../api/lock";
import { sendSample, startEnrolment } from "./api";
import { recordClip } from "./clip";
import { SetupView, type SetupViewProps } from "./SetupView";

const nothing = vi.fn();
const render = (props: Partial<SetupViewProps>) =>
  renderToStaticMarkup(
    <SetupView
      pin="123456"
      active={null}
      voice={{ prompts: ["Jarvis, what time is it", "Yuki, what time is it"], saved: { phone: 0, laptop: 0 } }}
      busy={false}
      recording={false}
      message={null}
      camera={<video />}
      onPin={nothing}
      onStart={nothing}
      onPhoto={nothing}
      onRecord={nothing}
      onFinish={nothing}
      onCancel={nothing}
      onLock={nothing}
      {...props}
    />,
  );

describe("SetupView", () => {
  it("has a Lock now button and needs the PIN to start", () => {
    expect(render({})).toContain("Lock now");
    expect(render({ pin: "" })).toContain('<button type="button" disabled="">Set up face');
    expect(render({})).toContain('<button type="button">Set up voice');
  });

  it("says which mic has no clips", () => {
    const page = render({ voice: { prompts: [], saved: { phone: 3, laptop: 0 } } });
    expect(page).toContain("3 clips from the phone.");
    expect(page).toContain("No clips from the laptop yet");
  });

  it("prompts the next sentence and saves only from the minimum", () => {
    const active = { kind: "voice" as const, id: "a", min: 10, max: 20, count: 1 };
    const page = render({ active });
    expect(page).toContain("Yuki, what time is it");
    expect(page).toContain('<button type="button" disabled="">Save');
    expect(render({ active: { ...active, count: 10 } })).toContain('<button type="button">Save');
    expect(page).toContain('<button type="button" disabled="">Set up face');
  });

  it("takes no more than the maximum", () => {
    const active = { kind: "face" as const, id: "a", min: 5, max: 10, count: 10 };
    expect(render({ active })).toContain('<button type="button" disabled="">Take photo');
    expect(render({ active: { ...active, count: 4 } })).toContain('<button type="button">Take photo');
  });
});

describe("enrolment requests", () => {
  it("sends the PIN to start and says which mic a sample came from", async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response("{}")));
    const deps: ClientDeps = { fetch, lock: createLock() };
    await startEnrolment("face", "123456", deps);
    await sendSample("abc", new Blob(["x"], { type: "audio/webm" }), "laptop", deps);
    expect(fetch.mock.calls[0]).toMatchObject(["/api/enroll", { body: '{"kind":"face","pin":"123456"}' }]);
    expect(fetch.mock.calls[1]).toMatchObject([
      "/api/enroll/abc/sample",
      { headers: { "Content-Type": "audio/webm", "X-Source": "laptop" } },
    ]);
  });
});

describe("recordClip", () => {
  const fake = (stop = vi.fn(() => Promise.resolve())) => ({
    stop,
    record: (onPart: (part: Blob) => void) => {
      onPart(new Blob(["ab"]));
      onPart(new Blob(["cd"]));
      return Promise.resolve({ mime: "audio/webm", stop });
    },
  });

  it("joins the parts into one clip", async () => {
    const { record } = fake();
    const clip = await (await recordClip(30, nothing, record)).stop();
    expect(clip.type).toBe("audio/webm");
    expect(await clip.text()).toBe("abcd");
  });

  it("reports the time limit, and not after it was stopped", async () => {
    vi.useFakeTimers();
    const late = vi.fn();
    await recordClip(2, late, fake().record);
    vi.advanceTimersByTime(2000);
    expect(late).toHaveBeenCalledTimes(1);
    const stopped = vi.fn();
    await (await recordClip(2, stopped, fake().record)).stop();
    vi.advanceTimersByTime(5000);
    expect(stopped).not.toHaveBeenCalled();
    vi.useRealTimers();
  });

  it("passes on a microphone that cannot be used", async () => {
    await expect(recordClip(2, nothing, () => Promise.reject(new Error("no microphone")))).rejects.toThrow("microphone");
  });
});

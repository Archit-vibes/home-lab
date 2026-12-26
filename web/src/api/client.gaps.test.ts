import { describe, expect, it, vi } from "vitest";
import { ApiError, request, type ClientDeps } from "./client";
import { createLock } from "./lock";

const deps = (answer: () => Promise<Response>) => ({ fetch: vi.fn(answer), lock: createLock() }) satisfies ClientDeps;
const respond = (body: BodyInit | null, status: number) => deps(() => Promise.resolve(new Response(body, { status })));

const caught = (promise: Promise<unknown>) =>
  promise.then(
    () => {
      throw new Error("expected a failure");
    },
    (reason: unknown) => {
      expect(reason).toBeInstanceOf(ApiError);
      return reason as ApiError;
    },
  );

describe("request failures", () => {
  it.each(["null", "5", '"x"', "{}", '{"error":null}', '{"error":{"code":5,"message":"m"}}', '{"detail":"x"}'])(
    "gives a plain error for the body %s",
    async (body) => {
      const fake = respond(body, 500);
      const error = await caught(request("/api/x", {}, fake));
      expect([error.code, error.message, error.status]).toEqual(["error", "The request failed (500).", 500]);
      expect(fake.lock.get()).toBe(false);
    },
  );

  it.each([403, 404, 413, 429, 503])("does not lock on a bare %i", async (status) => {
    const fake = respond("", status);
    await caught(request("/api/x", {}, fake));
    expect(fake.lock.get()).toBe(false);
  });

  it("treats an empty success as not understood", async () => {
    const error = await caught(request("/api/x", {}, respond(null, 204)));
    expect([error.code, error.status]).toEqual(["error", 204]);
  });

  it("turns a fetch that throws at once into offline", async () => {
    const fake = deps(() => {
      throw new TypeError("bad");
    });
    expect((await caught(request("/api/x", {}, fake))).code).toBe("offline");
  });

  it("does not try again", async () => {
    const fake = deps(() => Promise.reject(new TypeError("down")));
    await caught(request("/api/x", { method: "POST", json: { text: "x" } }, fake));
    expect(fake.fetch).toHaveBeenCalledTimes(1);
  });

  it("leaves the caller's headers as they were", async () => {
    const headers = { "X-Source": "phone" };
    await request("/api/x", { method: "POST", headers, json: {} }, respond("{}", 200));
    expect(headers).toEqual({ "X-Source": "phone" });
  });
});

describe("lock", () => {
  it("tells listeners of changes only, until they leave", () => {
    const lock = createLock();
    const listener = vi.fn();
    const leave = lock.subscribe(listener);
    lock.set(false);
    lock.set(true);
    lock.set(true);
    expect(listener).toHaveBeenCalledTimes(1);
    leave();
    lock.set(false);
    expect(listener).toHaveBeenCalledTimes(1);
  });
});

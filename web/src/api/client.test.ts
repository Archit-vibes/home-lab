import { describe, expect, it, vi } from "vitest";
import { ApiError, request, type ClientDeps } from "./client";
import { createLock } from "./lock";

function deps(response: Response | Error): ClientDeps & { fetch: ReturnType<typeof vi.fn> } {
  const fetch = vi.fn(() => (response instanceof Error ? Promise.reject(response) : Promise.resolve(response)));
  return { fetch, lock: createLock() };
}

const failure = (status: number, code: string, message = "No.") =>
  new Response(JSON.stringify({ error: { code, message } }), { status });

async function error(promise: Promise<unknown>): Promise<ApiError> {
  const caught: unknown = await promise.then(
    () => null,
    (reason: unknown) => reason,
  );
  expect(caught).toBeInstanceOf(ApiError);
  return caught as ApiError;
}

describe("request", () => {
  it("returns the JSON", async () => {
    await expect(request("/api/x", {}, deps(new Response('{"a":1}')))).resolves.toEqual({ a: 1 });
  });

  it("sends JSON with its type", async () => {
    const fake = deps(new Response("{}"));
    await request("/api/command", { method: "POST", json: { text: "note x" } }, fake);
    expect(fake.fetch).toHaveBeenCalledWith("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: '{"text":"note x"}',
      credentials: "same-origin",
    });
  });

  it("gives the server's code and message", async () => {
    const fake = deps(failure(409, "conflict", "That phrase exists."));
    const caught = await error(request("/api/x", {}, fake));
    expect([caught.code, caught.message, caught.status]).toEqual(["conflict", "That phrase exists.", 409]);
    expect(fake.lock.get()).toBe(false);
  });

  it("locks on `locked`", async () => {
    const fake = deps(failure(401, "locked"));
    await error(request("/api/x", {}, fake));
    expect(fake.lock.get()).toBe(true);
  });

  it("does not lock on a wrong PIN", async () => {
    const fake = deps(failure(401, "no_match"));
    expect((await error(request("/api/auth/pin", {}, fake))).code).toBe("no_match");
    expect(fake.lock.get()).toBe(false);
  });

  it("treats a bare 401 as locked", async () => {
    const fake = deps(new Response("", { status: 401 }));
    expect((await error(request("/api/x", {}, fake))).code).toBe("locked");
    expect(fake.lock.get()).toBe(true);
  });

  it("copes with an error page", async () => {
    const caught = await error(request("/api/x", {}, deps(new Response("<html>", { status: 502 }))));
    expect([caught.code, caught.status]).toEqual(["error", 502]);
  });

  it("refuses a success that is not JSON", async () => {
    expect((await error(request("/api/x", {}, deps(new Response("<html>"))))).code).toBe("error");
  });

  it("says when there is no answer", async () => {
    const caught = await error(request("/api/x", {}, deps(new TypeError("Failed to fetch"))));
    expect([caught.code, caught.status]).toEqual(["offline", 0]);
  });
});

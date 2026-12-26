import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createLock } from "../../api/lock";
import { readStats, type Stats } from "./api";
import { KEPT, POLL_MS, pollStats, type StatsState } from "./poll";
import { points, StatsView } from "./StatsView";

const GB = 1024 ** 3;
const stats = (cpu: number, backup: Stats["backup"] = null): Stats => ({
  cpu_percent: cpu,
  memory: { used_bytes: 2 * GB, total_bytes: 8 * GB },
  disk: { used_bytes: 100 * GB, total_bytes: 400 * GB },
  backup,
});

describe("readStats", () => {
  it("reads the route", async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify(stats(1)))));
    await expect(readStats({ fetch, lock: createLock() })).resolves.toEqual(stats(1));
    expect(fetch).toHaveBeenCalledWith("/api/stats", expect.objectContaining({ method: "GET" }));
  });
});

describe("points", () => {
  it("ends at the right edge, 100 at the top, and stays inside the box", () => {
    expect(points([0, 100])).toBe("98.3,40.0 100.0,0.0");
    expect(points([150, -5])).toBe("98.3,0.0 100.0,40.0");
    expect(points([])).toBe("");
    expect(points(Array.from({ length: KEPT }, () => 50)).startsWith("0.0,20.0 ")).toBe(true);
  });
});

describe("StatsView", () => {
  it("shows the newest reading beside three graphs", () => {
    const page = renderToStaticMarkup(<StatsView state={{ samples: [stats(1), stats(37.4)], error: null }} />);
    expect(page).toContain("CPU: 37%");
    expect(page).toContain("Memory: 2.0 of 8.0 GB");
    expect(page).toContain("Disk: 100.0 of 400.0 GB");
    expect(page.match(/<polyline/g)).toHaveLength(3);
    expect(page).toContain("No backup yet.");
  });

  it("shows the last backup, and a failed one as an alert", () => {
    const at = "2026-01-01T00:00:00Z";
    const view = (ok: boolean) =>
      renderToStaticMarkup(<StatsView state={{ samples: [stats(1, { at, ok })], error: null }} />);
    expect(view(true)).toContain("Last backup:");
    expect(view(true)).not.toContain('role="alert"');
    expect(view(false)).toContain('<p role="alert">The last backup failed:');
  });

  it("covers loading and failure", () => {
    expect(renderToStaticMarkup(<StatsView state={null} />)).toContain("Loading");
    expect(renderToStaticMarkup(<StatsView state={{ samples: [], error: "Down." }} />)).toContain("Down.");
  });
});

describe("pollStats", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("reads every five seconds, keeps the last minutes and stops", async () => {
    let cpu = 0;
    const load = vi.fn(() => Promise.resolve(stats(cpu++)));
    let state: StatsState = { samples: [], error: null };
    const stop = pollStats(load, (next) => {
      state = next;
    });
    await vi.advanceTimersByTimeAsync(POLL_MS * (KEPT + 2));
    expect(POLL_MS).toBeLessThanOrEqual(10_000);
    expect(state.samples).toHaveLength(KEPT);
    expect(state.samples.at(-1)?.cpu_percent).toBe(KEPT + 2);
    stop();
    await vi.advanceTimersByTimeAsync(POLL_MS * 3);
    expect(load).toHaveBeenCalledTimes(KEPT + 3);
  });

  it("keeps what it had when a read fails, and carries on", async () => {
    const load = vi
      .fn<() => Promise<Stats>>()
      .mockResolvedValueOnce(stats(1))
      .mockRejectedValueOnce(new Error("Down."))
      .mockResolvedValue(stats(2));
    const shown: StatsState[] = [];
    const stop = pollStats(load, (state) => shown.push(state));
    await vi.advanceTimersByTimeAsync(POLL_MS * 2);
    stop();
    expect(shown.map((state) => [state.samples.length, state.error])).toEqual([
      [1, null],
      [1, "Down."],
      [2, null],
    ]);
  });
});

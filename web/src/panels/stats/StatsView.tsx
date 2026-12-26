import type { Stats, Usage } from "./api";
import { KEPT, type StatsState } from "./poll";

const GB = 1024 ** 3;

const percent = (usage: Usage): number => (usage.total_bytes ? (100 * usage.used_bytes) / usage.total_bytes : 0);
const amount = (usage: Usage): string =>
  `${(usage.used_bytes / GB).toFixed(1)} of ${(usage.total_bytes / GB).toFixed(1)} GB`;

/** The points of a line over a 100 by 40 box: the newest at the right edge, 100% at the top. */
export function points(values: readonly number[]): string {
  const step = 100 / (KEPT - 1);
  return values
    .map((value, index) => {
      const x = 100 - (values.length - 1 - index) * step;
      const y = 40 - 0.4 * Math.min(100, Math.max(0, value));
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

function Graph({ name, now, values }: { name: string; now: string; values: number[] }) {
  return (
    <figure>
      <figcaption>
        {name}: {now}
      </figcaption>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label={`${name} over time`}>
        <polyline points={points(values)} />
      </svg>
    </figure>
  );
}

function Backup({ backup }: { backup: Stats["backup"] }) {
  if (!backup) return <p>No backup yet.</p>;
  const when = new Date(backup.at).toLocaleString();
  return backup.ok ? <p>Last backup: {when}</p> : <p role="alert">The last backup failed: {when}</p>;
}

export function StatsView({ state }: { state: StatsState | null }) {
  if (!state) return <p>Loading...</p>;
  const latest = state.samples.at(-1);
  return (
    <>
      {state.error && <p role="alert">{state.error}</p>}
      {latest && (
        <>
          <Graph
            name="CPU"
            now={`${latest.cpu_percent.toFixed(0)}%`}
            values={state.samples.map((sample) => sample.cpu_percent)}
          />
          <Graph name="Memory" now={amount(latest.memory)} values={state.samples.map((s) => percent(s.memory))} />
          <Graph name="Disk" now={amount(latest.disk)} values={state.samples.map((s) => percent(s.disk))} />
          <Backup backup={latest.backup} />
        </>
      )}
    </>
  );
}

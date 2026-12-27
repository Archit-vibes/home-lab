import type { MicState } from "./mic";

export interface MicViewProps {
  state: MicState;
  /** A spoken reply is playing. */
  speaking: boolean;
  onTap: () => void;
}

export function status({ phase, thinking, notice }: MicState, speaking: boolean): string {
  if (phase === "listening") return "Listening...";
  if (notice !== null) return notice;
  if (phase === "stopping" || thinking > 0) return "Thinking...";
  return speaking ? "Speaking..." : "";
}

export function MicView({ state, speaking, onTap }: MicViewProps) {
  const listening = state.phase === "listening";
  return (
    <div className="mic">
      <button
        type="button"
        aria-pressed={listening}
        disabled={state.phase === "starting" || state.phase === "stopping" || (!listening && state.connection !== "open")}
        onClick={onTap}
      >
        {listening ? "Stop and send" : "Talk"}
      </button>
      <p aria-live="polite">{status(state, speaking)}</p>
    </div>
  );
}

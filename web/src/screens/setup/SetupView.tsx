import type { ReactNode } from "react";
import type { Kind, Prompts, Started } from "./api";

export interface Active extends Started {
  kind: Kind;
  count: number;
}

export interface SetupViewProps {
  pin: string;
  /** The set-up in progress, if any. */
  active: Active | null;
  voice: Prompts | null;
  busy: boolean;
  recording: boolean;
  message: string | null;
  /** The camera picture, shown while the face is set up. */
  camera?: ReactNode;
  onPin: (pin: string) => void;
  onStart: (kind: Kind) => void;
  onPhoto: () => void;
  onRecord: () => void;
  onFinish: () => void;
  onCancel: () => void;
  onLock: () => void;
}

const MICS = { phone: "phone", laptop: "laptop" } as const;

type ProgressProps = Pick<SetupViewProps, "busy" | "onFinish" | "onCancel"> & { active: Active };

function Progress({ active, busy, onFinish, onCancel }: ProgressProps) {
  return (
    <>
      <p>
        {active.count} of at least {active.min} taken (at most {active.max}).
      </p>
      <button type="button" disabled={busy || active.count < active.min} onClick={onFinish}>
        Save
      </button>
      <button type="button" disabled={busy} onClick={onCancel}>
        Cancel
      </button>
    </>
  );
}

export function SetupView(props: SetupViewProps) {
  const { pin, active, voice, busy, recording, message, camera } = props;
  const start = (kind: Kind, label: string) => (
    <button
      type="button"
      disabled={busy || !pin || active !== null}
      onClick={() => {
        props.onStart(kind);
      }}
    >
      {label}
    </button>
  );
  const full = active !== null && active.count >= active.max;
  const prompt = voice && active && voice.prompts.length > 0 ? voice.prompts[active.count % voice.prompts.length] : null;
  return (
    <div className="setup">
      <button type="button" onClick={props.onLock}>
        Lock now
      </button>
      <p>Set-up needs your PIN. Only numbers are stored; photos and recordings are not kept.</p>
      <input
        type="password"
        inputMode="numeric"
        autoComplete="off"
        aria-label="PIN for set-up"
        placeholder="PIN"
        maxLength={32}
        value={pin}
        onChange={(event) => {
          props.onPin(event.target.value);
        }}
      />
      <p role="alert">{message}</p>

      <h3>Face</h3>
      {active?.kind === "face" ? (
        <>
          {camera}
          <button type="button" disabled={busy || full} onClick={props.onPhoto}>
            Take photo
          </button>
          <Progress active={active} busy={busy} onFinish={props.onFinish} onCancel={props.onCancel} />
        </>
      ) : (
        start("face", "Set up face")
      )}

      <h3>Voice</h3>
      {voice && (
        <ul>
          {Object.values(MICS).map((mic) => (
            <li key={mic}>
              {voice.saved[mic] > 0
                ? `${String(voice.saved[mic])} clips from the ${mic}.`
                : `No clips from the ${mic} yet: set up your voice on the ${mic} too.`}
            </li>
          ))}
        </ul>
      )}
      {active?.kind === "voice" ? (
        <>
          {prompt && (
            <p>
              Say: <strong>{prompt}</strong>
            </p>
          )}
          <button type="button" disabled={(busy || full) && !recording} onClick={props.onRecord}>
            {recording ? "Stop" : "Record"}
          </button>
          <Progress active={active} busy={busy || recording} onFinish={props.onFinish} onCancel={props.onCancel} />
        </>
      ) : (
        start("voice", "Set up voice")
      )}
    </div>
  );
}

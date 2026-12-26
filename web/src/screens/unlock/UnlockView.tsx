import { useState, type ReactNode } from "react";

export interface UnlockViewProps {
  /** What can unlock now; null until the server has said. */
  methods: readonly string[] | null;
  busy: boolean;
  message: string | null;
  /** The camera picture, shown with the face button. */
  camera?: ReactNode;
  onFace: () => void;
  onPin: (pin: string) => void;
}

export function UnlockView({ methods, busy, message, camera, onFace, onPin }: UnlockViewProps) {
  const [pin, setPin] = useState("");
  return (
    <div className="unlock">
      {methods?.includes("face") && (
        <>
          {camera}
          <button type="button" disabled={busy} onClick={onFace}>
            Unlock with face
          </button>
        </>
      )}
      {methods?.includes("pin") && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!pin || busy) return;
            onPin(pin);
            setPin("");
          }}
        >
          <input
            type="password"
            inputMode="numeric"
            autoComplete="off"
            aria-label="PIN"
            placeholder="PIN"
            maxLength={32}
            value={pin}
            onChange={(event) => {
              setPin(event.target.value);
            }}
          />
          <button type="submit" disabled={busy || !pin}>
            Unlock
          </button>
        </form>
      )}
      {methods !== null && !methods.includes("pin") && (
        <p>No PIN is set yet. Set one on the server with: python -m core.auth.set_pin</p>
      )}
      <p role="alert">{message}</p>
    </div>
  );
}

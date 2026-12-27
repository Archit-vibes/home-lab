import { avatarUrl } from "./api";
import type { PersonalityState } from "./personalities";

export interface PersonalityViewProps {
  state: PersonalityState;
  onSelect: (id: string) => void;
}

/** One button for each personality; the pressed one is who is listening. */
export function PersonalityView({ state, onSelect }: PersonalityViewProps) {
  return (
    <div className="personality">
      <div role="group" aria-label="Who is listening">
        {state.items.map(({ id, name }) => (
          <button
            key={id}
            type="button"
            aria-pressed={id === state.active}
            disabled={state.busy}
            onClick={() => {
              onSelect(id);
            }}
          >
            <img src={avatarUrl(id)} alt="" width={40} height={40} />
            <span>{name}</span>
          </button>
        ))}
      </div>
      {state.error && <p role="alert">{state.error}</p>}
    </div>
  );
}

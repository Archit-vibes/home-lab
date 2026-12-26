import type { Command } from "./api";
import type { EditorState } from "./editor";

export interface EditorViewProps {
  state: EditorState;
  /** Resolves true when saved, and the box is then emptied. */
  onAdd: (phrase: string, action: string) => Promise<boolean>;
  onRename: (id: number, phrase: string) => void;
  onToggle: (id: number, enabled: boolean) => void;
  onDelete: (id: number) => void;
}

const field = (form: HTMLFormElement, name: string): string => {
  const value = new FormData(form).get(name);
  return typeof value === "string" ? value : "";
};

// A message about a phrase far down the list must not stay out of sight.
const show = (element: HTMLElement | null) => element?.scrollIntoView({ block: "nearest" });

function Row({ command, onRename, onToggle, onDelete }: { command: Command } & Omit<EditorViewProps, "state" | "onAdd">) {
  const action = `${command.skill}.${command.action}`;
  const notes = [action, command.builtin && "built in", !command.enabled && "off", !command.available && "unavailable"];
  return (
    <li>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          onRename(command.id, field(event.currentTarget, "phrase"));
        }}
      >
        <input type="text" name="phrase" defaultValue={command.phrase} aria-label={`Phrase for ${action}`} />
        <p>{notes.filter(Boolean).join(", ")}</p>
        <div className="buttons">
          <button type="submit">Save</button>
          <button type="button" onClick={() => { onToggle(command.id, !command.enabled); }}>
            {command.enabled ? "Turn off" : "Turn on"}
          </button>
          <button type="button" onClick={() => { onDelete(command.id); }}>
            Delete
          </button>
        </div>
      </form>
    </li>
  );
}

export function EditorView({ state, onAdd, ...row }: EditorViewProps) {
  const { commands, actions, error, warning } = state;
  const name = (command: Command) => `${command.skill}.${command.action}`;
  return (
    <div className="editor">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          void onAdd(field(form, "phrase"), field(form, "action")).then((saved) => {
            if (saved) form.reset();
          });
        }}
      >
        <input type="text" name="phrase" aria-label="New phrase" placeholder="New phrase" />
        <select name="action" aria-label="Action">
          {actions.map(({ skill, action, params, available }) => (
            <option key={`${skill}.${action}`} value={`${skill}.${action}`}>
              {`${skill}.${action}`}
              {params.map((param) => ` {${param}}`).join("")}
              {available ? "" : " (not set up)"}
            </option>
          ))}
        </select>
        <button type="submit" disabled={actions.length === 0}>
          Add
        </button>
      </form>
      {error && (
        <p role="alert" ref={show}>
          {error}
        </p>
      )}
      {warning && (
        <p role="alert" ref={show}>
          Saved. {warning}
        </p>
      )}
      {!commands ? (
        !error && <p>Loading...</p>
      ) : (
        <ul aria-label="Phrases">
          {[...commands]
            .sort((a, b) => name(a).localeCompare(name(b)) || a.id - b.id)
            .map((command) => (
              // A new phrase makes a new row, so that its box shows what was saved.
              <Row key={`${String(command.id)}:${command.phrase}`} command={command} {...row} />
            ))}
        </ul>
      )}
    </div>
  );
}

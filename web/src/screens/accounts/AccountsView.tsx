import type { SyntheticEvent } from "react";
import { spoken, type Account, type Change, type NewAccount } from "./api";

export interface AccountsViewProps {
  /** Null while loading. */
  accounts: readonly Account[] | null;
  message: string | null;
  /** Whether this page is open on the machine running Jarvis, where Google can send the browser back. */
  local: boolean;
  onAdd: (account: NewAccount, done: () => void) => void;
  onChange: (id: string, change: Change) => void;
  onSignIn: (id: string) => void;
  onRemove: (account: Account) => void;
}

const field = (form: HTMLFormElement, name: string): string => {
  const found = new FormData(form).get(name);
  return typeof found === "string" ? found : "";
};

const COMMAND =
  "docker compose run --rm -p 127.0.0.1:8765:8765 jarvis python -m integrations.google.signin <name of the account>";

export function AccountsView(props: AccountsViewProps) {
  const { accounts, message, local, onAdd, onChange, onSignIn, onRemove } = props;

  const add = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    onAdd(
      {
        name: field(form, "name"),
        also: spoken(field(form, "also")),
        client_id: field(form, "client_id"),
        client_secret: field(form, "client_secret"),
      },
      () => {
        form.reset();
      },
    );
  };

  return (
    <div className="accounts">
      <p role="alert">{message}</p>
      {!local && (
        <p>
          Signing in to Google works only on the machine running Jarvis. Open this page there, or through an SSH tunnel
          (<code>ssh -L 8000:127.0.0.1:8000 you@the-laptop</code>, then open http://localhost:8000), or run there:{" "}
          <code>{COMMAND}</code>
        </p>
      )}
      {accounts === null && !message && <p>Loading...</p>}
      {accounts?.length === 0 && <p>No accounts yet.</p>}
      <ul>
        {accounts?.map((account) => (
          <li key={account.id}>
            <p>
              <strong>{account.name}</strong>
              {account.default && " (default)"} {account.signed_in ? "signed in" : "not signed in"}
            </p>
            <form
              key={`${account.name}|${account.also.join()}`}
              onSubmit={(event) => {
                event.preventDefault();
                const form = event.currentTarget;
                onChange(account.id, { name: field(form, "name"), also: spoken(field(form, "also")) });
              }}
            >
              <label>
                Name <input name="name" defaultValue={account.name} />
              </label>
              <label>
                Also called <input name="also" defaultValue={account.also.join(", ")} />
              </label>
              <button type="submit">Save names</button>
            </form>
            <div role="group">
              {!account.default && (
                <button
                  type="button"
                  onClick={() => {
                    onChange(account.id, { default: true });
                  }}
                >
                  Make default
                </button>
              )}
              <button
                type="button"
                disabled={!local}
                onClick={() => {
                  onSignIn(account.id);
                }}
              >
                {account.signed_in ? "Sign in again" : "Sign in with Google"}
              </button>
              <button
                type="button"
                onClick={() => {
                  onRemove(account);
                }}
              >
                {account.from_env ? "Remove sign-in" : "Remove"}
              </button>
            </div>
          </li>
        ))}
      </ul>
      <h3>Add an account</h3>
      <ol>
        <li>Sign in to the browser as the Google account you want to add.</li>
        <li>
          Open{" "}
          <a href="https://console.cloud.google.com/auth/overview/personal" target="_blank" rel="noreferrer">
            Google&apos;s Personal mode setup
          </a>{" "}
          and make a client of the type Desktop app. Only the account that made it can use it. A work or school account
          may need its administrator.
        </li>
        <li>
          Turn on the{" "}
          <a
            href="https://console.cloud.google.com/apis/enableflow;apiid=gmail.googleapis.com"
            target="_blank"
            rel="noreferrer"
          >
            Gmail API
          </a>{" "}
          and the{" "}
          <a
            href="https://console.cloud.google.com/apis/enableflow;apiid=calendar-json.googleapis.com"
            target="_blank"
            rel="noreferrer"
          >
            Calendar API
          </a>{" "}
          in the same project.
        </li>
        <li>Fill this in, press Add, then Sign in with Google.</li>
      </ol>
      <form onSubmit={add}>
        <label>
          Name <input name="name" required placeholder="college" autoComplete="off" />
        </label>
        <label>
          Also called <input name="also" placeholder="second" autoComplete="off" />
        </label>
        <label>
          Client ID <input name="client_id" required autoComplete="off" />
        </label>
        <label>
          Client secret <input name="client_secret" type="password" required autoComplete="off" />
        </label>
        <button type="submit">Add</button>
      </form>
    </div>
  );
}

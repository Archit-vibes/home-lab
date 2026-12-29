import { useEffect, useState } from "react";
import type { ScreenDef } from "../../registry";
import { AccountsView } from "./AccountsView";
import { accountsApi, type Account } from "./api";
import "./accounts.css";

const api = accountsApi();

function Accounts() {
  const [accounts, setAccounts] = useState<readonly Account[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const read = () =>
    api.list().then(setAccounts, (error: unknown) => {
      setMessage(error instanceof Error ? error.message : "The accounts could not be read.");
    });
  /** Runs one change, says what went wrong, and reads the list again. */
  const run = (work: () => Promise<unknown>) => {
    setMessage(null);
    work()
      .catch((error: unknown) => {
        setMessage(error instanceof Error ? error.message : "That did not work.");
      })
      .finally(() => void read());
  };
  useEffect(() => {
    void read();
  }, []);

  return (
    <AccountsView
      accounts={accounts}
      message={message}
      local={["127.0.0.1", "localhost"].includes(window.location.hostname)}
      onAdd={(account, done) => {
        run(async () => {
          await api.add(account);
          done();
        });
      }}
      onChange={(id, change) => {
        run(() => api.change(id, change));
      }}
      onSignIn={(id) => {
        run(async () => {
          window.location.assign(await api.signIn(id));
        });
      }}
      onRemove={(account) => {
        if (window.confirm(`Remove Jarvis's sign-in for "${account.name}"? Nothing at Google is deleted.`)) {
          run(() => api.remove(account.id));
        }
      }}
    />
  );
}

export default { id: "accounts", title: "Accounts", order: 60, component: Accounts } satisfies ScreenDef;

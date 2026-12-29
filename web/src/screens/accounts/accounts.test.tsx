import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AccountsView, type AccountsViewProps } from "./AccountsView";
import { spoken } from "./api";

const props: AccountsViewProps = {
  accounts: [{ id: "env", name: "main", also: [], default: true, signed_in: false, from_env: true }],
  message: null,
  local: true,
  onAdd: vi.fn(),
  onChange: vi.fn(),
  onSignIn: vi.fn(),
  onRemove: vi.fn(),
};

describe("the Accounts page", () => {
  it("lists an account and hides the secret while typing", () => {
    const page = renderToStaticMarkup(<AccountsView {...props} />);
    expect(page).toContain("not signed in");
    expect(page).toMatch(/<input type="password"[^>]*name="client_secret"/);
    expect(page).not.toContain("SSH tunnel");
  });

  it("says where signing in must be done when the page is elsewhere", () => {
    const page = renderToStaticMarkup(<AccountsView {...props} local={false} />);
    expect(page).toContain("SSH tunnel");
    expect(page).toContain("integrations.google.signin");
  });

  it("splits spoken names on commas", () => {
    expect(spoken(" second, , work mail ")).toEqual(["second", "work mail"]);
  });
});

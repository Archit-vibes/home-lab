import { isValidElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { CommandView, type CommandViewProps } from "./CommandView";
import type { ConversationState } from "./conversation";

const state: ConversationState = { entries: [], draft: "", confirm: null, connection: "open", notice: null };
const confirm = { id: "k", expires_at: "2026-01-01T00:00:00Z" };
const props = (change: Partial<ConversationState>): CommandViewProps => ({
  state: { ...state, ...change },
  onDraft: vi.fn(),
  onSubmit: vi.fn(),
  onAnswer: vi.fn(),
});
const render = (change: Partial<ConversationState>) => renderToStaticMarkup(<CommandView {...props(change)} />);

/** The click handlers of the buttons in an element tree, by label. */
function clicks(node: ReactNode, found: Record<string, () => void> = {}): Record<string, () => void> {
  if (Array.isArray(node)) for (const child of node as ReactNode[]) clicks(child, found);
  else if (isValidElement<{ children?: ReactNode; onClick?: () => void }>(node)) {
    const { children, onClick } = node.props;
    if (onClick && typeof children === "string") found[children] = onClick;
    else clicks(children, found);
  }
  return found;
}

describe("CommandView", () => {
  it("shows HTML in a command and a reply as text", () => {
    const html = "<img src=x onerror=alert(1)>";
    const page = render({ entries: [{ id: "c1", command: html, reply: `'); DROP TABLE notes;-- ${html}` }] });
    expect(page).not.toContain("<img");
    expect(page).toContain("&lt;img src=x onerror=alert(1)&gt;");
  });

  it("has Yes and No only while a confirmation is pending", () => {
    expect(render({})).not.toContain(">Yes<");
    const page = render({ confirm });
    expect(page).toContain(">Yes<");
    expect(page).toContain(">No<");
  });

  it("answers from the buttons", () => {
    const given = props({ confirm });
    const found = clicks(CommandView(given));
    found.Yes?.();
    found.No?.();
    expect(vi.mocked(given.onAnswer).mock.calls).toEqual([["yes"], ["no"]]);
  });

  it("says when the server can't be reached, and stops sending", () => {
    const page = render({ connection: "lost", draft: "note abc", confirm });
    expect(page).toContain("Can&#x27;t reach Jarvis. Reconnecting...");
    expect(page).toContain('value="note abc"');
    expect(page.match(/disabled=""/g)).toHaveLength(3);
  });

  it("shows no connection message when connected", () => {
    expect(render({})).toContain('<p role="status"></p>');
  });
});

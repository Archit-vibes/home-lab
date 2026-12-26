import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../../api/client";
import { createLock } from "../../api/lock";
import { editorApi, type Command, type EditorApi } from "./api";
import { createEditor, type EditorState } from "./editor";
import { EditorView } from "./EditorView";

const command = (id: number, fields: Partial<Command> = {}): Command => ({
  id,
  phrase: `phrase ${String(id)}`,
  skill: "notes",
  action: "add",
  enabled: true,
  builtin: false,
  available: true,
  ...fields,
});
const action = { skill: "notes", action: "add", params: ["text"], available: true, reason: null };

const fakeApi = (changes: Partial<EditorApi> = {}): EditorApi => ({
  commands: vi.fn(() => Promise.resolve([command(1)])),
  actions: vi.fn(() => Promise.resolve([action])),
  add: vi.fn(() => Promise.resolve({ item: command(2), warning: null })),
  change: vi.fn(() => Promise.resolve({ item: command(1), warning: "Close to “x”" })),
  remove: vi.fn(() => Promise.resolve({ deleted: true })),
  ...changes,
});

const view = (state: Partial<EditorState>) =>
  renderToStaticMarkup(
    <EditorView
      state={{ commands: [], actions: [action], error: null, warning: null, ...state }}
      onAdd={() => Promise.resolve(true)}
      onRename={() => undefined}
      onToggle={() => undefined}
      onDelete={() => undefined}
    />,
  );

describe("editorApi", () => {
  it("sends each change to its route", async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ items: [] }))));
    const api = editorApi({ fetch, lock: createLock() });
    await api.commands();
    await api.actions();
    await api.add("jot {text}", "notes", "add");
    await api.change(3, { enabled: false });
    await api.remove(3);
    const calls = fetch.mock.calls as unknown as [string, RequestInit][];
    expect(calls.map(([path, init]) => [init.method, path, init.body])).toEqual([
      ["GET", "/api/commands", undefined],
      ["GET", "/api/actions", undefined],
      ["POST", "/api/commands", '{"phrase":"jot {text}","skill":"notes","action":"add"}'],
      ["PATCH", "/api/commands/3", '{"enabled":false}'],
      ["DELETE", "/api/commands/3", undefined],
    ]);
  });
});

describe("createEditor", () => {
  it("adds to the action chosen and reads the list again", async () => {
    const api = fakeApi();
    const editor = createEditor(api);
    await editor.open();
    await expect(editor.add("jot {text}", "notes.add")).resolves.toBe(true);
    expect(api.add).toHaveBeenCalledWith("jot {text}", "notes", "add");
    expect(api.commands).toHaveBeenCalledTimes(2);
  });

  it("keeps the warning of a saved phrase until the screen is opened again", async () => {
    const editor = createEditor(fakeApi());
    await editor.change(1, { phrase: "y" });
    expect(editor.get().warning).toBe("Close to “x”");
    await editor.open();
    expect(editor.get().warning).toBeNull();
  });

  it("says why a change was refused", async () => {
    const refused = () => Promise.reject(new ApiError("conflict", "Already used.", 409));
    const editor = createEditor(fakeApi({ add: refused, remove: refused }));
    await expect(editor.add("x", "notes.add")).resolves.toBe(false);
    expect(editor.get().error).toBe("Already used.");
    expect(editor.get().commands).toHaveLength(1);
    await expect(editor.remove(1)).resolves.toBe(false);
  });

  it("says why the list could not be read", async () => {
    const editor = createEditor(fakeApi({ commands: () => Promise.reject(new Error("Down.")) }));
    await editor.open();
    expect(editor.get()).toMatchObject({ commands: null, error: "Down." });
  });
});

describe("EditorView", () => {
  it("lists each phrase with its action, state and buttons", () => {
    const commands = [command(1, { builtin: true, enabled: false }), command(2, { available: false })];
    const page = view({ commands });
    expect(page).toContain("notes.add, built in, off");
    expect(page).toContain("notes.add, unavailable");
    expect(page).toContain("Turn on");
    expect(page).toContain("Turn off");
    expect(page).toContain("notes.add {text}");
  });

  it("shows the warning and the error, and HTML as text", () => {
    const page = view({ commands: [command(1, { phrase: "<b>" })], warning: "Close to “x”", error: "No." });
    expect(page).toContain("Saved. Close to “x”");
    expect(page).toContain("No.");
    expect(page).not.toContain("<b>");
  });

  it("covers loading", () => {
    expect(view({ commands: null })).toContain("Loading");
  });
});

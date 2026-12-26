import { useEffect, useState, useSyncExternalStore } from "react";
import type { ScreenDef } from "../../registry";
import { editorApi } from "./api";
import { createEditor } from "./editor";
import { EditorView } from "./EditorView";
import "./editor.css";

function CommandEditor() {
  const [editor] = useState(() => createEditor(editorApi()));
  const state = useSyncExternalStore(editor.subscribe, editor.get, editor.get);
  useEffect(() => void editor.open(), [editor]);
  return (
    <EditorView
      state={state}
      onAdd={editor.add}
      onRename={(id, phrase) => void editor.change(id, { phrase })}
      onToggle={(id, enabled) => void editor.change(id, { enabled })}
      onDelete={(id) => void editor.remove(id)}
    />
  );
}

export default { id: "editor", title: "Commands", order: 20, component: CommandEditor } satisfies ScreenDef;

import { loader } from "@monaco-editor/react";
import type * as Monaco from "monaco-editor";

let initialized: Promise<void> | undefined;
export function loadEditor() {
  return (initialized ??= new Promise<void>((resolve, reject) => {
    const browser = window as Window & {
      monaco?: typeof Monaco;
      MonacoEnvironment?: Monaco.Environment;
    };
    browser.MonacoEnvironment = {
      getWorker: () => new Worker("/monaco/worker.js"),
    };
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "/monaco/editor.css";
    const script = document.createElement("script");
    script.src = "/monaco/editor.js";
    script.onload = () => {
      if (!browser.monaco) {
        reject(Error("Editor unavailable"));
        return;
      }
      loader.config({ monaco: browser.monaco });
      resolve();
    };
    script.onerror = () => reject(Error("Cannot load local editor"));
    document.head.append(css, script);
  }));
}

export const diffLifecycle = {
  keepCurrentOriginalModel: true,
  keepCurrentModifiedModel: true,
  onMount(editor: Monaco.editor.IStandaloneDiffEditor) {
    const models = editor.getModel();
    editor.onDidDispose(() =>
      queueMicrotask(() => {
        models?.original.dispose();
        models?.modified.dispose();
      }),
    );
  },
};

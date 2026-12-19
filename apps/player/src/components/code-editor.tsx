"use client";

import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { cpp } from "@codemirror/lang-cpp";
import { java } from "@codemirror/lang-java";
import { javascript } from "@codemirror/lang-javascript";
import { php } from "@codemirror/lang-php";
import { python } from "@codemirror/lang-python";
import { PostgreSQL, sql } from "@codemirror/lang-sql";
import { bracketMatching, indentOnInput } from "@codemirror/language";
import { EditorState, type Extension } from "@codemirror/state";
import { EditorView, keymap, lineNumbers } from "@codemirror/view";
import { useEffect, useRef } from "react";

function language(name: string): Extension {
  switch (name) {
    case "python":
      return python();
    case "javascript":
      return javascript();
    case "typescript":
      return javascript({ typescript: true });
    case "java":
      return java();
    case "cpp":
      return cpp();
    case "php":
      return php();
    case "sql":
      return sql({ dialect: PostgreSQL });
    default:
      return [];
  }
}

/**
 * The code editor (CodeMirror 6, self-hosted: no CDN). Only the size of a paste is reported, never its content;
 * Tab leaves the editor so keyboard and screen-reader users are never trapped. Code is always LTR, also in a Persian page.
 */
export function CodeEditor({
  value,
  language: lang,
  readOnly,
  label,
  onChange,
  onPaste,
}: {
  value: string;
  language: string;
  readOnly?: boolean;
  label: string;
  onChange(value: string): void;
  onPaste(size: number): void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const handlers = useRef({ onChange, onPaste });
  // before the effect that builds the editor, so its first keystroke already meets the right handlers
  useEffect(() => {
    handlers.current = { onChange, onPaste };
  });

  useEffect(() => {
    if (!host.current) return;
    const state = EditorState.create({
      doc: value,
      extensions: [
        lineNumbers(),
        history(),
        bracketMatching(),
        indentOnInput(),
        language(lang),
        keymap.of([...defaultKeymap, ...historyKeymap]),
        EditorView.editable.of(!readOnly),
        EditorState.readOnly.of(Boolean(readOnly)),
        EditorView.contentAttributes.of({ "aria-label": label, dir: "ltr" }),
        EditorView.updateListener.of((update) => {
          if (update.docChanged) handlers.current.onChange(update.state.doc.toString());
        }),
        EditorView.domEventHandlers({
          paste: (event) => {
            handlers.current.onPaste(event.clipboardData?.getData("text/plain").length ?? 0);
            return false;
          },
        }),
        EditorView.theme({
          "&": { height: "22rem", fontSize: "0.9rem" },
          ".cm-scroller": { fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace" },
        }),
      ],
    });
    view.current = new EditorView({ state, parent: host.current });
    return () => view.current?.destroy();
    // the editor is rebuilt only when the language changes; typing never recreates it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang, readOnly]);

  useEffect(() => {
    const current = view.current;
    if (current && current.state.doc.toString() !== value)
      current.dispatch({ changes: { from: 0, to: current.state.doc.length, insert: value } });
  }, [value]);

  return (
    <div ref={host} dir="ltr" className="overflow-hidden rounded-md border border-line-strong bg-surface text-start" />
  );
}

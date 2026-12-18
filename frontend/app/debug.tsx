"use client";
import { useState } from "react";
import dynamic from "next/dynamic";
import { loadEditor, diffLifecycle } from "./editor";
const Edit = dynamic(
  async () => {
    await loadEditor();
    return (await import("@monaco-editor/react")).default;
  },
  { ssr: false },
);
const Diff = dynamic(
  async () => {
    await loadEditor();
    return (await import("@monaco-editor/react")).DiffEditor;
  },
  { ssr: false },
);
type Files = Record<string, string>;
type Finding = {
  path: string;
  line: number;
  name: string;
  confirmed: boolean;
  source: string;
};
type Report = {
  files: Files;
  details: string;
  id: string;
  status: string;
  events: string[];
  decision: string;
  findings?: Finding[];
  issues?: Array<
    Finding & {
      category: string;
      cause: string;
      risk: string;
      confidence: number;
      new: string;
      severity: string;
      function: string;
    }
  >;
  diff: string;
  corrected: Files;
  seconds: number;
  summary?: Record<string, number>;
  usage?: { tokens: number; requests: number };
  validation: object;
  evidence: object[];
  attempts: object[];
};
export type API = (path: string, body?: object) => Promise<Report>;
const ext: Files = {
  py: "Python",
  java: "Java",
  js: "JavaScript",
  ts: "TypeScript",
  c: "C",
  cpp: "C++",
  sql: "SQL",
};
function download(name: string, text: string | Blob) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text]));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
export default function Debug({ api, base }: { api: API; base: string }) {
  const [files, setFiles] = useState<Files>({ "main.py": "" }),
    [path, select] = useState("main.py"),
    [lang, language] = useState("Auto"),
    [details, describe] = useState(""),
    [consent, allow] = useState(false),
    [execute, run] = useState(false),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [report, show] = useState<Report>();
  const detected = ext[path.split(".").pop() || ""] || "plaintext",
    mode = (lang === "Auto" ? detected : lang)
      .toLowerCase()
      .replace("c++", "cpp");
  function pasteExtension(source: string) {
    if (
      /^\s*(SELECT|INSERT INTO|CREATE TABLE|WITH\s+\w+\s+AS|UPDATE\s+\w+\s+SET)\b/i.test(
        source,
      )
    )
      return "sql";
    if (/\bpublic\s+(class|static)|System\.out\./.test(source)) return "java";
    if (/std::|#include\s*<iostream>/.test(source)) return "cpp";
    if (/#include\s*[<"]|\bint main\(/.test(source)) return "c";
    if (/\binterface\s+\w+|:\s*(string|boolean|number)\b/.test(source))
      return "ts";
    if (/\b(function|const|let|var)\s+\w+|=>|console\.log/.test(source))
      return "js";
    return "py";
  }
  function reset(f: Files) {
    setFiles(f);
    select(Object.keys(f)[0]);
    show(undefined);
    allow(false);
    run(false);
    describe("");
    language("Auto");
  }
  async function task(fn: () => Promise<void>) {
    wait(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  function debug(focus = "") {
    task(async () => {
      show(undefined);
      let snapshot = files;
      if (
        lang === "Auto" &&
        path === "main.py" &&
        Object.keys(files).length === 1
      ) {
        const name = "main." + pasteExtension(files[path]);
        snapshot = { [name]: files[path] };
        select(name);
        setFiles(snapshot);
      }
      const { id } = await api("/debug", {
        files: snapshot,
        language: lang,
        details,
        consent,
        execute,
        focus,
      });
      for (let i = 0; i < 900; i++) {
        const r = await api("/debug/" + id);
        show(r);
        if (r.status !== "Running") {
          const first = r.issues?.[0] || r.findings?.[0];
          if (first) select(first.path);
          return;
        }
        await new Promise((r) => setTimeout(r, 800));
      }
      throw Error("Polling timed out");
    });
  }
  const corrected = report?.corrected?.[path],
    approved = report?.decision === "Approve";
  return (
    <section className="debug">
      <fieldset disabled={busy}>
        <h2>Source snapshot</h2>
        <button
          className="minor"
          onClick={() =>
            task(async () => {
              const key = prompt("Saved debugger session ID")?.trim();
              if (!key) return;
              if (!/^[0-9a-f]{32}$/.test(key))
                throw Error("Invalid session ID");
              const prior = await api("/debug/" + key);
              if (!prior.files)
                throw Error("Session has no completed snapshot");
              reset(prior.files);
              describe(prior.details);
              show(prior);
              select(prior.issues?.[0]?.path || Object.keys(prior.files)[0]);
            })
          }
        >
          Open saved session
        </button>
        <small>
          Local analysis by default. Remove secrets. Source and reports are
          stored in your local database.
        </small>
        <div className="tools">
          <button className="minor" onClick={() => reset({ "main.py": "" })}>
            Paste Code
          </button>
          {["Upload File", "Upload Multiple Files", "Upload Project ZIP"].map(
            (label, i) => (
              <label key={label} className="minor">
                {label}
                <input
                  hidden
                  type="file"
                  multiple={i === 1}
                  onChange={(e) => {
                    const list = Array.from(e.target.files || []);
                    e.target.value = "";
                    if (list.length)
                      task(async () => {
                        if (list.reduce((a, b) => a + b.size, 0) > 1000000)
                          throw Error("Upload exceeds 1 MB");
                        if (i === 2) {
                          const data = new Uint8Array(
                            await list[0].arrayBuffer(),
                          );
                          reset(
                            (await api("/debug/import", {
                              archive: btoa(
                                Array.from(data, (n) =>
                                  String.fromCharCode(n),
                                ).join(""),
                              ),
                            })) as unknown as Files,
                          );
                        } else {
                          const f: Files = {};
                          for (const file of list) {
                            if (file.name in f) throw Error("Duplicate file");
                            f[file.name] = new TextDecoder("utf-8", {
                              fatal: true,
                            }).decode(await file.arrayBuffer());
                          }
                          reset(f);
                        }
                      });
                  }}
                />
              </label>
            ),
          )}
          <button
            className="minor"
            onClick={() => {
              const url = prompt("Authorized HTTPS GitHub repository URL");
              if (url)
                task(async () =>
                  reset(
                    (await api("/debug/import", {
                      url,
                      branch: prompt("Branch", "main") || "main",
                    })) as unknown as Files,
                  ),
                );
            }}
          >
            Import GitHub Repository
          </button>
          <select
            aria-label="Language"
            value={lang}
            onChange={(e) => {
              const l = e.target.value;
              language(l);
              show(undefined);
              if (
                Object.keys(files).length === 1 &&
                path.startsWith("main.") &&
                l !== "Auto"
              ) {
                const p = "main." + Object.keys(ext).find((k) => ext[k] === l);
                setFiles({ [p]: files[path] });
                select(p);
              }
            }}
          >
            <option>Auto</option>
            {Object.values(ext).map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
        </div>
        <textarea
          maxLength={4000}
          placeholder="Optional expected behavior, actual output, error, stack trace, logs or metrics"
          value={details}
          onChange={(e) => {
            describe(e.target.value);
            show(undefined);
          }}
        />
        <label>
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => allow(e.target.checked)}
          />{" "}
          I authorize sending source, context and test feedback to configured AI
          providers
        </label>
        <label>
          <input
            type="checkbox"
            checked={execute}
            onChange={(e) => run(e.target.checked)}
          />{" "}
          Run Python tests in disposable offline Docker
        </label>
        <div className="tools">
          <button
            className="primary"
            disabled={!files[path]?.trim()}
            onClick={() => debug()}
          >
            Debug Code
          </button>
          {report && (
            <button className="minor" onClick={() => debug()}>
              Retry Investigation
            </button>
          )}{" "}
          {busy ? "Working..." : report?.status} {report?.events?.join(" / ")}
        </div>
        {error && <p role="alert">{error}</p>}
        <div className="tools">
          {Object.keys(files).map((p) => (
            <button
              key={p}
              className={p === path ? "primary" : "minor"}
              onClick={() => select(p)}
            >
              {p}
            </button>
          ))}
          {detected}
        </div>
        {corrected !== undefined && report?.diff ? (
          <Diff
            {...diffLifecycle}
            height="360px"
            language={mode}
            original={files[path]}
            modified={corrected}
            options={{
              readOnly: true,
              renderSideBySide: true,
              enableSplitViewResizing: true,
            }}
          />
        ) : (
          <Edit
            key={path + String(report?.id)}
            height="320px"
            language={mode}
            value={files[path]}
            onChange={(v) => {
              if (v !== files[path]) {
                setFiles({ ...files, [path]: v || "" });
                show(undefined);
              }
            }}
            options={{ readOnly: busy, minimap: { enabled: false } }}
            onMount={(editor, m) => {
              const model = editor.getModel();
              if (model)
                m.editor.setModelMarkers(
                  model,
                  "tracepoint",
                  (report?.findings || [])
                    .filter((f) => f.path === path)
                    .map((f) => ({
                      message: f.name,
                      startLineNumber: f.line,
                      endLineNumber: f.line,
                      startColumn: 1,
                      endColumn: model.getLineMaxColumn(f.line),
                      severity: f.confirmed ? 8 : 4,
                    })),
                );
            }}
          />
        )}
        {report?.usage && (
          <>
            <h2>Reliability report</h2>
            <small>Session {report.id}</small>
            <p>
              {report.seconds}s / {report.usage.requests} requests /{" "}
              {report.usage.tokens} reported tokens. Tests cover exercised
              behavior only. Confidence is a model estimate.
            </p>
            {report.summary && (
              <div className="tools">
                {Object.entries(report.summary).map(([k, v]) => (
                  <b key={k}>
                    {k.replaceAll("_", " ")} {v}
                  </b>
                ))}
              </div>
            )}
            {report.findings?.length === 0 && !report.issues?.length && (
              <p>
                No findings returned. Local static analysis covers Python only.
              </p>
            )}
            {report.findings?.map((f, i) => (
              <p key={i}>
                <button onClick={() => select(f.path)}>
                  {f.path}:{f.line}
                </button>{" "}
                {f.confirmed ? "Confirmed" : "Suspected"} / {f.name}{" "}
                <code>{f.source}</code>{" "}
                {consent && (
                  <button onClick={() => debug(f.path + ":" + f.line)}>
                    Fix this finding
                  </button>
                )}
              </p>
            ))}
            {report.issues?.map((f, i) => (
              <article key={i}>
                <b>
                  AI suspicion / {f.severity} / {f.category} / {f.path}:{f.line}{" "}
                  {f.function} ({f.confidence})
                </b>
                <p>{f.cause}</p>
                <pre>
                  {f.source} → {f.new}
                </pre>
                Risk: {f.risk}{" "}
                <button
                  disabled={!consent}
                  onClick={() => debug(f.path + ":" + f.line)}
                >
                  Fix Individual Issue
                </button>
              </article>
            ))}
            {consent && <button onClick={() => debug()}>Fix All</button>}
            {Object.entries({
              Evidence: report.evidence,
              Validation: report.validation,
              Attempts: report.attempts,
              "Unified diff": report.diff,
            }).map(([k, v]) => (
              <details key={k}>
                <summary>{k}</summary>
                <pre>
                  {typeof v === "string" ? v : JSON.stringify(v, null, 2)}
                </pre>
              </details>
            ))}
            <div className="tools">
              <button
                onClick={() =>
                  download("report.json", JSON.stringify(report, null, 2))
                }
              >
                Download Debugging Report
              </button>
              {report.diff && (
                <>
                  {" "}
                  {report.decision}
                  {["Revalidate", "Approve", "Reject"].map((a) => (
                    <button
                      disabled={a === "Revalidate" && !execute}
                      key={a}
                      onClick={() =>
                        task(async () =>
                          show(await api("/debug/" + report.id + "/" + a, {})),
                        )
                      }
                    >
                      {a} Fix
                    </button>
                  ))}
                  {approved && (
                    <>
                      <button
                        onClick={() =>
                          navigator.clipboard.writeText(corrected!)
                        }
                      >
                        Copy Corrected Code
                      </button>
                      <button
                        onClick={() =>
                          download(path.split("/").pop()!, corrected!)
                        }
                      >
                        Download Corrected File
                      </button>
                      <button
                        onClick={() =>
                          task(async () => {
                            const response = await fetch(
                              base + "/debug/" + report.id + "/archive",
                            );
                            if (!response.ok) throw Error("Approval required");
                            download("corrected.zip", await response.blob());
                          })
                        }
                      >
                        Download Corrected Project ZIP
                      </button>
                      <button onClick={() => download("fix.diff", report.diff)}>
                        Download Unified Diff
                      </button>
                    </>
                  )}
                </>
              )}
            </div>
          </>
        )}
      </fieldset>
    </section>
  );
}

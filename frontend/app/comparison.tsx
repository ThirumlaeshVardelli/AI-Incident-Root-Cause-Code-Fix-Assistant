"use client";
import { useState, useEffect } from "react";
type Row = {
  arm: string;
  id: number;
  files: Record<string, string>;
  model: string;
  corrected: Record<string, string>;
  issues: object[];
  passed: string[];
  failed: string[];
  status: string;
  success: boolean;
  contract: string;
};
type Results = {
  progress: Record<string, number>;
  size: number;
  retry_after: number;
  complete: boolean;
  differences: Record<string, { absolute: number | null }>;
  archived: boolean;
  metrics: Record<string, Record<string, number | null>>;
  points: number;
  relative: number | null;
  paired: object;
  paired_ids: Record<string, number[]>;
  assessment?: { method: string; counts: Record<string, number> };
  interval: number[] | null;
  rows: Row[];
};
const names: Record<string, string> = {
  A: "Standalone",
  B: "LLM + RAG",
  C: "RAG + static",
  D: "Tracepoint",
};
export default function Comparison({ base }: { base: string }) {
  const [run, set] = useState("final1"),
    [data, show] = useState<Results>(),
    [error, fail] = useState(false),
    [id, pick] = useState(1);
  useEffect(() => {
    let active = true;
    async function read() {
      try {
        const res = await fetch(base + "/comparison?run=" + run);
        if (!res.ok) throw Error();
        const d = await res.json();
        if (active) {
          show(d);
          fail(false);
        }
      } catch {
        if (active) fail(true);
      }
    }
    read();
    const t = setInterval(read, 20000);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, [run, base]);
  return (
    <section className="debug">
      <h2>Paired Python evaluation</h2>
      <select
        aria-label="Comparison run"
        value={run}
        onChange={(e) => {
          set(e.target.value);
          show(undefined);
          pick(1);
        }}
      >
        <option value="final1">Held-out / one attempt</option>
        <option value="final2">Held-out / two-call ceiling</option>
        <option value="pilot1">Development pilot only</option>
      </select>
      {error ? (
        <p>Results unavailable</p>
      ) : !data ? (
        <p>Loading results...</p>
      ) : (
        <>
          <div className="tools">
            {Object.entries(data.progress).map(([a, n]) => (
              <label key={a}>
                {names[a]} {n}/{data.size}
                <br />
                <progress value={n} max={data.size} />
              </label>
            ))}
          </div>
          <p>
            Same model and contracts. Independent hidden checks after
            submission. Detection requires exact file and line. Verified repairs
            pass all defect and control tests. Root cause requires separate
            explanation review. Missing grades show as N/A. Pilot explanations
            were reviewed by the coding assistant.
          </p>
          {!data.complete ? (
            <>
              <h3>Incomplete / no comparative conclusions</h3>
              {data.retry_after > 0 && (
                <p>
                  Last provider retry deadline{" "}
                  {new Date(data.retry_after * 1000).toLocaleString()}
                </p>
              )}
            </>
          ) : (
            <>
              <h3>
                {run === "pilot1"
                  ? "Pilot only / one development case"
                  : data.metrics.A.root_cause === null
                    ? "All programs graded / explanation review pending"
                    : "Complete held-out run"}
              </h3>
              <p>
                Tracepoint minus standalone {data.points.toFixed(2)} percentage
                points / relative{" "}
                {data.relative === null
                  ? "undefined"
                  : data.relative.toFixed(2) + "%"}{" "}
                {data.interval &&
                  " / paired bootstrap 95% interval " +
                    data.interval.map((x) => x.toFixed(2)).join(" to ")}
              </p>
              <p>
                {data.archived ? "Archived measurement" : "Local run"} /{" "}
                {data.rows[0].model}
              </p>
              <div className="tools">
                {Object.entries(data.paired).map(([key, value]) => (
                  <b key={key}>
                    {key} {String(value)}
                  </b>
                ))}
              </div>
              {data.assessment && (
                <p>
                  {data.assessment.method} /{" "}
                  {Object.entries(data.assessment.counts)
                    .map(([k, v]) => k + " " + v)
                    .join(", ")}
                  . Independent human assessment has not been verified.
                </p>
              )}
              {["D only", "A only"].map((key) => (
                <details key={key}>
                  <summary>
                    {key === "D only"
                      ? "Tracepoint-only repairs"
                      : "Standalone-only repairs"}{" "}
                    ({data.paired_ids[key].length})
                  </summary>
                  <div className="tools">
                    {data.paired_ids[key].map((n) => (
                      <button
                        key={n}
                        onClick={() => {
                          pick(n);
                          document
                            .getElementById("inspect-program")
                            ?.scrollIntoView();
                        }}
                      >
                        Program {n}
                      </button>
                    ))}
                  </div>
                </details>
              ))}
              <div style={{ overflowX: "auto" }}>
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      {Object.values(names).map((a) => (
                        <th key={a}>{a}</th>
                      ))}
                      <th>Tracepoint minus standalone</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.keys(data.metrics.A)
                      .filter((k) => k !== "categories")
                      .map((k) => {
                        const values = Object.keys(names).map(
                          (a) => data.metrics[a][k],
                        );
                        const max = Math.max(1, ...values.map((v) => v || 0));
                        return (
                          <tr key={k}>
                            <td>{k.replaceAll("_", " ")}</td>
                            {values.map((v, i) => (
                              <td key={i}>
                                {v === null ? (
                                  "N/A"
                                ) : (
                                  <>
                                    {v.toFixed(3)}
                                    <div
                                      style={{
                                        height: 5,
                                        width: (100 * v) / max + "%",
                                        background: "#3474ce",
                                      }}
                                    />
                                  </>
                                )}
                              </td>
                            ))}
                            <td>
                              {data.differences[k].absolute?.toFixed(3) ??
                                "N/A"}
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
              <small>
                Rates are fractions. Bars scale to each row. Hidden counts
                individual defect checks. Verified counts complete
                regression-free repairs.
              </small>
              <details>
                <summary>By category</summary>
                {Object.keys(names).map((a) => (
                  <pre key={a}>
                    {names[a]}{" "}
                    {JSON.stringify(data.metrics[a].categories, null, 2)}
                  </pre>
                ))}
              </details>
              <h2 id="inspect-program">Inspect a program</h2>
              <select value={id} onChange={(e) => pick(Number(e.target.value))}>
                {Array.from({ length: data.size }, (_, i) => (
                  <option key={i} value={i + 1}>
                    Program {i + 1}
                  </option>
                ))}
              </select>
              {data.rows
                .filter((r) => r.id === id)
                .map((r) => (
                  <details key={r.arm}>
                    <summary>
                      {names[r.arm]} / {r.status} /{" "}
                      {r.success ? "Verified repair" : "No repair credited"}
                    </summary>
                    <p>{r.contract}</p>
                    {Object.entries(r.files).map(([path, source]) => (
                      <div key={path}>
                        <b>{path}</b>
                        <div className="pair">
                          <pre>{source}</pre>
                          <pre>
                            {r.corrected[path] ?? "No applicable change"}
                          </pre>
                        </div>
                      </div>
                    ))}
                    <pre>
                      {JSON.stringify(
                        {
                          findings: r.issues,
                          passed: r.passed,
                          failed: r.failed,
                        },
                        null,
                        2,
                      )}
                    </pre>
                  </details>
                ))}
            </>
          )}
        </>
      )}
    </section>
  );
}

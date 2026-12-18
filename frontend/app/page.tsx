"use client";
import Comparison from "./comparison";
import Debug from "./debug";
import { useEffect, useState } from "react";
import {
  Activity,
  LayoutDashboard,
  ListFilter,
  Plus,
  FolderGit2,
  Workflow,
  GitCompare,
  FlaskConical,
  ChartColumn,
  Settings,
  ArrowRight,
} from "lucide-react";
import {
  ResponsiveContainer,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  AreaChart,
  Area,
  BarChart,
  Bar,
  Cell,
} from "recharts";
import * as Tabs from "@radix-ui/react-tabs";
import dynamic from "next/dynamic";
import { loadEditor, diffLifecycle } from "./editor";
const Editor = dynamic(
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
const base = "http://127.0.0.1:8000";
async function api(path: string, body?: object) {
  const res = await fetch(
    base + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await res.json();
  if (!res.ok) throw Error(data.detail || "Request failed");
  return data;
}
const pages = [
  "Overview",
  "Incidents",
  "New investigation",
  "Repository",
  "Investigation",
  "Fix review",
  "Validation",
  "Analytics",
  "Settings",
  "AI Code Debugger",
  "LLM vs Tracepoint",
];
const icons = [
  LayoutDashboard,
  ListFilter,
  Plus,
  FolderGit2,
  Workflow,
  GitCompare,
  FlaskConical,
  ChartColumn,
  Settings,
  Workflow,
  ChartColumn,
];
type Fields = Record<string, string>;
type Row = {
  id: number;
  title: string;
  status: string;
  severity: string;
  created: string;
  service: string;
};
type Doc = {
  bm25: number;
  semantic: number | null;
  trace: boolean;
  path: string;
  symbol: string;
  start: number;
  end: number;
  text: string;
  score: number;
};
type Test = {
  log: string;
  passed: string[];
  failed: string[];
  code: number;
  seconds: number;
};
type Run = {
  attempt?: number;
  mode?: string;
  verified: boolean;
  baseline: Test;
  patched: Test;
  regressions: string[];
  patch: { diff: string };
};
type Detail = Row & {
  data: Fields;
  decision: string;
  stages: string[];
  repo: { files?: Fields; commits: string[] };
  history: Run[];
  result: {
    mode: string;
    usage?: { requests: number; tokens: number; reported: number };
    error?: string;
    missing?: string[];
    next: string;
    cause: Fields;
    evidence: Doc[];
    patch: {
      path: string;
      original: string;
      updated: string;
      diff: string;
      reason: string;
      risks: string;
      expected: string;
    };
  };
};
type Stats = {
  total: number;
  open: number;
  resolved: number;
  validated: number;
  attempts: number;
  rate: number;
  success: number;
  seconds: number;
  trend: [string, number][];
  severity: Record<string, number>;
  providers: Record<string, { attempts: number; verified: number }>;
};
function Facts({ data }: { data: object }) {
  return (
    <dl>
      {Object.entries(data).map(([k, v]) => (
        <div
          key={k}
          className="grid grid-cols-[34%_1fr] gap-2 border-b border-slate-100 py-3 break-words"
        >
          <dt className="capitalize text-slate-500">
            {k.replaceAll("_", " ")}
            {k === "confidence" ? " (model estimate)" : ""}
          </dt>
          <dd className="min-w-0 whitespace-pre-wrap">
            {v === null
              ? "Unavailable"
              : typeof v === "object"
                ? JSON.stringify(v)
                : String(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}
function Evidence({ docs }: { docs: Doc[] }) {
  return docs.map((d) => (
    <details key={d.path + d.start}>
      <summary>
        {d.path} L{d.start}-{d.end} / {d.symbol} Â· {d.score}
      </summary>
      <small>
        BM25 {d.bm25} / cosine {d.semantic ?? "off"}{" "}
        {d.trace && "/ stack frame match"}
      </small>
      <pre>{d.text}</pre>
    </details>
  ));
}
export default function Home() {
  const [page, go] = useState(0),
    [rows, setRows] = useState<Row[]>([]),
    [current, set] = useState<Detail>(),
    [stats, metrics] = useState<Stats>(),
    [settings, config] = useState<{ live: boolean }>(),
    [scores, evaluate] = useState({}),
    [measured, setMeasured] = useState<Record<string, number | null> | null>(
      null,
    ),
    [bench, compare] = useState<Record<string, Record<string, number>>>({}),
    [samples, seed] = useState<Fields[]>([]),
    [form, fill] = useState<Fields>({}),
    [live, mode] = useState(false),
    [error, warn] = useState(""),
    [busy, wait] = useState(false),
    [term, filter] = useState(""),
    [sev, severity] = useState(""),
    [status, state] = useState(""),
    [file, pick] = useState(""),
    [query, ask] = useState(""),
    [docs, results] = useState<Doc[]>([]);
  async function refresh() {
    const [r, m] = await Promise.all([
      api("/incidents?limit=200"),
      api("/metrics"),
    ]);
    setRows(r);
    metrics(m);
  }
  useEffect(() => {
    Promise.all([
      api("/incidents?limit=200").then(setRows),
      api("/metrics").then(metrics),
      api("/settings").then(config),
      api("/evaluation").then(evaluate),
      api("/benchmark").then(compare),
      api("/benchmark/live")
        .then(setMeasured)
        .catch(() => setMeasured(null)),
      api("/samples").then((s) => {
        seed(s);
        fill(s[0]);
      }),
    ]).catch(() =>
      warn("Cannot reach API. Start FastAPI on port 8000 and reload."),
    );
  }, []);
  async function action(fn: () => Promise<void>) {
    wait(true);
    warn("");
    try {
      await fn();
    } catch (e) {
      warn(String(e));
    } finally {
      wait(false);
    }
  }
  const path = "/incidents/" + current?.id;
  async function open(id: number, target = 4) {
    pick("");
    results([]);
    set(await api("/incidents/" + id));
    go(target);
  }
  async function run(id: number, external: boolean, only = false) {
    const consent =
      external &&
      confirm(
        "Authorize offline Docker execution of this external snapshot and generated changes? Only approve reviewed code.",
      );
    if (only && external && !consent) return;
    const p = "/incidents/" + id;
    await api(
      p +
        (only ? "/validate" : "/investigate") +
        "?execute=" +
        (!external || consent) +
        "&authorize_external=" +
        consent,
      {},
    );
    await new Promise<void>((resolve, reject) => {
      const stream = new EventSource(base + p + "/events");
      stream.onmessage = (e) => {
        const event = JSON.parse(e.data);
        set((c) => (c?.id === id ? { ...c, ...event } : c));
        if (
          ["Resolved", "Failed"].includes(event.status) ||
          (event.stages.includes("Report") && event.status === "Fix generated")
        ) {
          stream.close();
          resolve();
        }
      };
      stream.onerror = () => {
        stream.close();
        reject(Error("Stream closed. Reopen incident to refresh."));
      };
    });
    const finished = await api(p);
    set((c) => (c?.id === id ? finished : c));
    await refresh();
  }
  const filtered = rows.filter(
    (r) =>
      (!sev || r.severity === sev) &&
      (!status || r.status === status) &&
      (r.title + r.service).toLowerCase().includes(term.toLowerCase()),
  );
  const table = (
    <section className="overflow-auto">
      <h2>{page === 0 ? "Recent investigations" : "Incident history"}</h2>
      <div className="rowitem text-slate-500 text-xs">
        <span>ID</span>
        <span>INCIDENT</span>
        <span>SERVICE</span>
        <span>SEVERITY</span>
        <span>STATUS</span>
      </div>
      {(page === 0 ? rows.slice(0, 5) : filtered).map((r) => (
        <button
          className="rowitem"
          key={r.id}
          onClick={() => action(() => open(r.id))}
        >
          <span>INC-{r.id}</span>
          <div className="break-words">
            {r.title}
            <small>{new Date(r.created).toLocaleString()}</small>
          </div>
          <span>{r.service}</span>
          <span className={"badge " + r.severity}>{r.severity}</span>
          <span className={"badge " + r.status}>{r.status}</span>
        </button>
      ))}
      {!filtered.length && page === 1 && <small>No matching incidents</small>}
      {!rows.length && (
        <button className="minor" onClick={() => go(2)}>
          Start a sample investigation <ArrowRight size={15} />
        </button>
      )}
    </section>
  );
  const report = current?.result,
    patch = report?.patch,
    files = current?.repo.files,
    selected = file || Object.keys(files || {})[0];
  return (
    <>
      <aside>
        <div className="flex items-center gap-3 text-xl font-bold text-white mb-8 px-3">
          <Activity color="#4fdec4" size={29} />
          Tracepoint
        </div>
        {pages.map((p, i) => {
          const Icon = icons[i];
          return (
            <button
              key={p}
              onClick={() => go(i)}
              className={page === i ? "active" : ""}
            >
              <Icon size={18} />
              {p}
            </button>
          );
        })}
      </aside>
      <main className="space-y-5">
        <header className="flex justify-between flex-wrap gap-4 items-center">
          <div>
            <small>ENGINEERING / INCIDENT LAB</small>
            <h1>{pages[page]}</h1>
          </div>
          {page !== 2 && (
            <button className="primary" onClick={() => go(2)}>
              <Plus size={17} />
              New investigation
            </button>
          )}
        </header>
        {error && (
          <section role="alert" className="text-red-700">
            {error}
          </section>
        )}
        {busy && (
          <div role="status" className="animate-pulse text-teal-700">
            Processing request...
          </div>
        )}
        {(page === 0 || page === 7) && stats && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              {Object.entries({
                "Total incidents": stats.total,
                Open: stats.open,
                Resolved: stats.resolved,
                "Validated runs": stats.validated,
              }).map(([k, v]) => (
                <article key={k}>
                  <small>{k}</small>
                  <strong>{v}</strong>
                </article>
              ))}
            </div>
            <div className="flex flex-wrap gap-6 text-slate-600">
              <span>
                Investigation success <b>{stats.success ?? "--"}%</b>
              </span>
              <span>
                Mean duration <b>{stats.seconds ?? "--"} s</b>
              </span>
              <span>
                Validation pass rate <b>{stats.rate ?? "--"}%</b> across{" "}
                {stats.attempts} runs
              </span>
            </div>
            <div className="grid lg:grid-cols-[1.6fr_1fr] gap-4">
              <section>
                <h2>Incidents by day</h2>
                <ResponsiveContainer width="100%" height={205}>
                  <AreaChart
                    data={stats.trend.map(([day, count]) => ({ day, count }))}
                  >
                    <CartesianGrid vertical={false} stroke="#edf1f6" />
                    <XAxis dataKey="day" fontSize={11} />
                    <YAxis width={25} allowDecimals={false} />
                    <Tooltip />
                    <Area
                      isAnimationActive={false}
                      dataKey="count"
                      stroke="#0f9488"
                      fill="#cdf5ec"
                      dot
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </section>
              <section>
                <h2>Severity distribution</h2>
                <ResponsiveContainer width="100%" height={205}>
                  <BarChart
                    data={["Critical", "High", "Medium", "Low"].map(
                      (level) => ({ level, count: stats.severity[level] || 0 }),
                    )}
                  >
                    <XAxis dataKey="level" fontSize={11} />
                    <YAxis width={24} allowDecimals={false} />
                    <Tooltip />
                    <Bar
                      isAnimationActive={false}
                      dataKey="count"
                      radius={[6, 6, 0, 0]}
                    >
                      {["#db5362", "#ed984a", "#537fe1", "#26af99"].map((c) => (
                        <Cell key={c} fill={c} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </section>
            </div>
            {page === 7 ? (
              <section>
                {measured && (
                  <>
                    <h2>Live model benchmark</h2>
                    <small>
                      Saved run on {measured.incidents} synthetic incidents.
                      Demo fixtures and user history are excluded.
                    </small>
                    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 my-4">
                      {Object.entries({
                        "Exact fault location": measured.cause_location,
                        "Applicable patch": measured.applicable,
                        "Contract tests passed": measured.repaired,
                        "Verified repair":
                          Number(measured.strict_repairs) /
                          Number(measured.incidents),
                      }).map(([name, value]) => (
                        <article key={name}>
                          <small>{name}</small>
                          <strong>
                            {value === null
                              ? "Unknown"
                              : (value * 100).toFixed(1) + "%"}
                          </strong>
                        </article>
                      ))}
                    </div>
                    <small>
                      {measured.validated_attempts} validated proposals /{" "}
                      {measured.evidence_rechecks ?? 0} evidence rechecks /{" "}
                      {measured.refined_incidents} cases with patch retries /{" "}
                      {measured.reported_tokens?.toLocaleString() ?? "Unknown"}{" "}
                      reported tokens across {measured.responses_with_usage}{" "}
                      responses ({measured.requests} requests)
                    </small>
                    <p className="text-slate-600 mb-6">
                      Exact location requires the correct file, function and
                      line. Verified repairs also passed two independent probes
                      per patch ({measured.extra_passed}/{measured.extra_tests}{" "}
                      probes passed). Median time{" "}
                      {measured.median_seconds?.toFixed(1)} s, including pacing.
                    </p>
                  </>
                )}
                <h2>Independent retrieval benchmark</h2>
                <small>
                  Saved results for 30 synthetic incidents. These scores measure
                  source localization only.
                </small>
                <div className="overflow-auto">
                  <table className="w-full text-left my-4">
                    <thead>
                      <tr>
                        {["Method", "Hit@1", "Hit@3", "Hit@5", "MRR"].map(
                          (k) => (
                            <th key={k} className="p-2">
                              {k}
                            </th>
                          ),
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(bench).map(([method, line]) => (
                        <tr key={method} className="border-t border-slate-100">
                          <td className="p-2 capitalize">{method}</td>
                          {["hit@1", "hit@3", "hit@5", "mrr"].map((k) => (
                            <td className="p-2" key={k}>
                              {line[k].toFixed(3)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <h2>Demo retrieval / six labeled queries</h2>
                <Facts data={scores} />
                <small>
                  One relevant function per query. Each query includes its
                  symbol.
                </small>
                <h2>Validation by generator</h2>
                <Facts
                  data={Object.fromEntries(
                    Object.entries(stats.providers).map(([name, v]) => [
                      name,
                      v.verified + " of " + v.attempts + " verified",
                    ]),
                  )}
                />
              </section>
            ) : (
              table
            )}
          </>
        )}
        {page === 1 && (
          <>
            <div className="flex gap-3 flex-wrap">
              <input
                placeholder="Search title or service"
                value={term}
                onChange={(e) => filter(e.target.value)}
              />
              <select
                aria-label="Filter severity"
                value={sev}
                onChange={(e) => severity(e.target.value)}
              >
                <option value="">All severities</option>
                {["Critical", "High", "Medium", "Low"].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
              <select
                aria-label="Filter status"
                value={status}
                onChange={(e) => state(e.target.value)}
              >
                <option value="">All statuses</option>
                {Array.from(new Set(rows.map((r) => r.status))).map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </div>
            {table}
          </>
        )}
        {page === 2 && (
          <section>
            <form
              className="grid md:grid-cols-2 gap-4"
              onSubmit={(e) => {
                e.preventDefault();
                const save =
                  (e.nativeEvent as SubmitEvent).submitter?.id === "save";
                action(async () => {
                  const row = await api("/incidents", {
                    ...form,
                    language: form.language || "Python",
                    branch: form.branch || "main",
                    live,
                  });
                  await refresh();
                  await open(row.id);
                  if (!save) await run(row.id, !!form.url);
                });
              }}
            >
              <label>
                Sample scenario
                <select
                  value={form.service || ""}
                  onChange={(e) =>
                    fill(
                      samples.find((s) => s.service === e.target.value) || {},
                    )
                  }
                >
                  <option value="">Custom</option>
                  {samples.map((s) => (
                    <option value={s.service} key={s.service}>
                      {s.title}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Severity
                <select
                  value={form.severity || "High"}
                  onChange={(e) => fill({ ...form, severity: e.target.value })}
                >
                  {["Critical", "High", "Medium", "Low"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              {[
                "title",
                "service",
                "description",
                "error",
                "trace",
                "logs",
                "expected",
                "observed",
                "language",
                "url",
                "branch",
              ].map((k) => {
                const Tag = ["description", "trace", "logs", "error"].includes(
                  k,
                )
                  ? "textarea"
                  : "input";
                return (
                  <label key={k} className="capitalize">
                    {k === "url" ? "GitHub HTTPS URL (optional)" : k}
                    <Tag
                      required={["title", "service"].includes(k)}
                      value={form[k] || ""}
                      placeholder={
                        k === "branch"
                          ? "main"
                          : k === "language"
                            ? "Python"
                            : ""
                      }
                      onChange={(e) => fill({ ...form, [k]: e.target.value })}
                    />
                  </label>
                );
              })}
              <label>
                Upload UTF-8 logs
                <input
                  type="file"
                  accept=".txt,.log"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f)
                      action(async () => {
                        if (f.size > 32000 || !/[.](log|txt)$/i.test(f.name))
                          throw Error("Use .log or .txt up to 32 KB");
                        const logs = new TextDecoder("utf8", {
                          fatal: true,
                        }).decode(await f.arrayBuffer());
                        if (logs.includes("\0")) throw Error("Binary file");
                        fill({ ...form, logs });
                      });
                  }}
                />
              </label>
              <div className="col-span-full">
                <label>
                  <input
                    type="checkbox"
                    disabled={!settings?.live}
                    checked={live}
                    onChange={(e) => mode(e.target.checked)}
                  />{" "}
                  Live AI Â· sends incident and source context to provider
                </label>
                <small>
                  Demo uses the selected sample service and a fixed patch.
                  Remove secrets before submission. Save first to inspect a
                  GitHub snapshot.
                </small>
              </div>
              <div className="flex gap-3">
                <button className="minor" id="save" disabled={busy}>
                  Save
                </button>
                <button className="primary" disabled={busy}>
                  Investigate
                </button>
              </div>
            </form>
          </section>
        )}
        {page >= 3 && page <= 6 && (
          <>
            <section>
              <select
                aria-label="Active incident"
                value={current?.id || ""}
                onChange={(e) =>
                  action(() => open(Number(e.target.value), page))
                }
              >
                <option disabled value="">
                  Choose an incident
                </option>
                {rows.map((r) => (
                  <option key={r.id} value={r.id}>
                    INC-{r.id} / {r.title}
                  </option>
                ))}
              </select>
              {current && (
                <>
                  <small>
                    {current.status} /{" "}
                    {report?.mode ||
                      (current.data.live ? "Live AI" : "Deterministic demo")}
                  </small>
                  <div className="flex flex-wrap gap-2">
                    {pages.slice(3, 7).map((x, i) => (
                      <button
                        key={x}
                        className={page === 3 + i ? "primary" : "minor"}
                        onClick={() => go(3 + i)}
                      >
                        {x}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </section>
            {current && page === 3 && (
              <section className="space-y-3">
                <button
                  disabled={busy}
                  className="primary"
                  onClick={() =>
                    action(async () => {
                      await api(path + "/index", {});
                      await open(current.id, 3);
                    })
                  }
                >
                  Import and index
                </button>
                {files && (
                  <>
                    <small>
                      {Object.keys(files).length} indexed files /{" "}
                      {current.repo.commits.join(", ") || "Local sample"}
                    </small>
                    <select
                      aria-label="Source file"
                      value={selected}
                      onChange={(e) => pick(e.target.value)}
                    >
                      {Object.keys(files).map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                    <Editor
                      height="330px"
                      theme="vs-dark"
                      language={
                        selected.endsWith(".py") ? "python" : "plaintext"
                      }
                      value={files[selected]}
                      options={{ readOnly: true }}
                    />
                    <input
                      placeholder="Search code"
                      value={query}
                      onChange={(e) => ask(e.target.value)}
                    />
                    <button
                      className="minor"
                      disabled={busy || !query.trim()}
                      onClick={() =>
                        action(async () =>
                          results(
                            await api(
                              path + "/search?q=" + encodeURIComponent(query),
                            ),
                          ),
                        )
                      }
                    >
                      Retrieve
                    </button>
                    <Evidence docs={docs} />
                  </>
                )}
              </section>
            )}
            {current && page === 4 && (
              <section>
                <h2>Workflow</h2>
                <div className="flex gap-2 flex-wrap mb-5">
                  {current.stages.map((s, i) => (
                    <span className="badge" key={i}>
                      {i + 1}. {s}
                    </span>
                  ))}
                </div>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() =>
                    action(() => run(current.id, !!current.data.url))
                  }
                >
                  Run investigation
                </button>
                <details>
                  <summary>Incident input</summary>
                  <Facts data={current.data} />
                </details>
                {report?.evidence && (
                  <>
                    <h2>Supporting evidence</h2>
                    <Evidence docs={report.evidence} />
                  </>
                )}
                {report?.error && (
                  <p role="alert" className="text-red-700">
                    {report.error}
                  </p>
                )}
                {report?.usage?.requests ? (
                  <small>
                    {report.usage.requests} model requests /{" "}
                    {report.usage.reported ? report.usage.tokens : "Unknown"}{" "}
                    reported tokens ({report.usage.reported} responses with
                    usage)
                  </small>
                ) : null}
                {report?.missing?.length ? (
                  <Facts data={{ "Missing evidence": report.missing }} />
                ) : null}
                {report?.cause && (
                  <>
                    <h2>Probable cause</h2>
                    <Facts data={report.cause} />
                    <small>{report.next}</small>
                    {patch && (
                      <button className="minor" onClick={() => go(5)}>
                        Review patch
                      </button>
                    )}
                  </>
                )}
              </section>
            )}
            {current && page === 5 && (
              <section>
                {patch ? (
                  <>
                    <h2>
                      {patch.path} / {current.decision}
                    </h2>
                    <Facts
                      data={{
                        reason: patch.reason,
                        expected: patch.expected,
                        risks: patch.risks,
                      }}
                    />
                    <Diff
                      {...diffLifecycle}
                      height="380px"
                      theme="vs-dark"
                      language="python"
                      original={patch.original}
                      modified={patch.updated}
                      options={{ readOnly: true, renderSideBySide: true }}
                    />
                    <details>
                      <summary>Unified diff</summary>
                      <pre>{patch.diff}</pre>
                    </details>
                    <small>
                      Decisions are recorded locally. No files are pushed.
                    </small>
                    <div className="flex gap-3">
                      {["Approved", "Rejected"].map((d) => (
                        <button
                          key={d}
                          className="minor"
                          disabled={busy}
                          onClick={() =>
                            action(async () => {
                              await api(path + "/decision?decision=" + d, {});
                              await open(current.id, 5);
                            })
                          }
                        >
                          {d === "Approved" ? "Approve" : "Reject"}
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  "Generate a patch in Investigation."
                )}
              </section>
            )}
            {current && page === 6 && (
              <section>
                <button
                  className="primary"
                  disabled={!patch || busy}
                  onClick={() =>
                    action(() => run(current.id, !!current.data.url, true))
                  }
                >
                  Validate in Docker
                </button>
                <small>{current.history.length} recorded runs</small>
                {current.history
                  .slice()
                  .reverse()
                  .map((v, i) => (
                    <article key={i}>
                      <h2>
                        {v.mode} / Attempt {v.attempt ?? 1} /{" "}
                        {v.verified ? "Verified by tests" : "Unverified"} /{" "}
                        {v.regressions.length} regressions
                      </h2>
                      <Tabs.Root defaultValue="patched">
                        <Tabs.List className="flex gap-3">
                          {["baseline", "patched"].map((t) => (
                            <Tabs.Trigger
                              className="minor data-[state=active]:underline"
                              key={t}
                              value={t}
                            >
                              {t}
                            </Tabs.Trigger>
                          ))}
                        </Tabs.List>
                        {(["baseline", "patched"] as const).map((t) => (
                          <Tabs.Content key={t} value={t}>
                            <small>
                              Exit {v[t].code} / {v[t].seconds}s /{" "}
                              {v[t].passed.length} passed / {v[t].failed.length}{" "}
                              failed
                            </small>
                            <pre>{v[t].log}</pre>
                          </Tabs.Content>
                        ))}
                      </Tabs.Root>
                      <details>
                        <summary>Tested patch</summary>
                        <pre>{v.patch.diff}</pre>
                      </details>
                    </article>
                  ))}
              </section>
            )}
          </>
        )}
        {page === 10 && <Comparison base={base} />}
        {page === 9 && <Debug api={api} base={base} />}
        {page === 8 && settings && (
          <section>
            <h2>Provider and execution settings</h2>
            <Facts data={settings} />
            <small>
              Change server environment variables and restart the API to update
              these values.
            </small>
          </section>
        )}
      </main>
    </>
  );
}

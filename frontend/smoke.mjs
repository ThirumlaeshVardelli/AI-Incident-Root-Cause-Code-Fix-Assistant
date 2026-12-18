import { chromium } from "playwright-core";
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(14000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const { SMOKE_API, SMOKE_UI, SMOKE_RUN } = process.env;
  if (!SMOKE_API || !SMOKE_UI || !SMOKE_RUN) throw Error("Use scripts/e2e.py");
  const response = await page.request.get(SMOKE_API + "/smoke-identity");
  if ((await response.json()).run !== SMOKE_RUN)
    throw Error("Wrong test server");
  await page.route("http://127.0.0.1:8000/**", (route) => route.abort());
  await page.addInitScript((api) => {
    const rewrite = (url) =>
      String(url).replace("http://127.0.0.1:8000/", api + "/");
    const nativeFetch = window.fetch.bind(window);
    window.fetch = (url, options) =>
      nativeFetch(typeof url === "string" ? rewrite(url) : url, options);
    window.EventSource = class extends EventSource {
      constructor(url, options) {
        super(rewrite(url), options);
      }
    };
  }, SMOKE_API);
  await page.goto(SMOKE_UI);
  await page.getByText("Total incidents").waitFor();
  if (process.env.SMOKE_EMPTY === "1") {
    await page.getByText("Start a sample investigation").click();
    await page.getByRole("heading", { name: "New investigation" }).waitFor();
    console.log("Empty state passed");
    await browser.close();
    process.exit(0);
  }
  await page.locator("header button").click();
  const live = process.env.SMOKE_LIVE === "1";
  if (live) await page.getByRole("checkbox", { name: /Live AI/ }).check();
  await page.getByRole("button", { name: "Investigate", exact: true }).click();
  await page
    .getByText(
      live ? /(Resolved|Failed) \/ Live AI/ : /Resolved \/ Deterministic demo/,
    )
    .waitFor({ timeout: 220000 });
  if (live && (await page.getByText(/Failed \/ Live AI/).count())) {
    const row = await (
      await page.request.get(SMOKE_API + "/incidents/2")
    ).json();
    throw Error(
      "Live validation failed: " + (row.result.error || row.result.next),
    );
  }
  await page.getByText("Review patch").click();
  await page.locator(".monaco-diff-editor").first().waitFor();
  await page.getByText("Approve", { exact: true }).click();
  await page.getByText(/service.py \/ Approved/).waitFor();
  await page.locator("aside").getByText("Validation").click();
  await page.getByText(/Verified by tests/).waitFor();
  await page.locator("aside").getByText("Repository").click();
  await page.locator(".monaco-editor").first().waitFor();
  await page.locator("aside").getByText("Overview").click();
  await page.getByText("Validated runs").waitFor();
  await page.locator("aside").getByText("Analytics").click();
  await page.getByText("Live model benchmark").waitFor();
  await page.getByText("Verified repair", { exact: true }).waitFor();
  await page.getByText("Independent retrieval benchmark").waitFor();
  await page.getByRole("cell", { name: "semantic" }).waitFor();
  if (!live) await (await import("./dashboard-checks.mjs")).exercise(page);
  if (errors.length) throw Error(errors.join("\n"));
  if (live) {
    const row = await (
      await page.request.get(SMOKE_API + "/incidents/2")
    ).json();
    if (
      !row.data.live ||
      row.result.usage.reported < 2 ||
      !row.result.validation.verified
    )
      throw Error("Incomplete live provider run");
    console.log("Live browser passed", row.result.usage, row.seconds);
  } else console.log("Browser demo passed");
} finally {
  await browser.close();
}

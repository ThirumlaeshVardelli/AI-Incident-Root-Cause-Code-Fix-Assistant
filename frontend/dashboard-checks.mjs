import { mkdir } from "node:fs/promises";
import assert from "node:assert/strict";

export async function exercise(page) {
  const nav = (name) =>
    page.locator("aside").getByRole("button", { name, exact: true }).click();
  const button = (name) =>
    page.locator("main").getByRole("button", { name, exact: true });
  const shot = async (name) => {
    if (process.env.SMOKE_SHOTS !== "1") return;
    await mkdir("docs/screenshots", { recursive: true });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(1700);
    await page.screenshot({
      path: "docs/screenshots/" + name + ".png",
      fullPage: true,
      animations: "disabled",
    });
  };
  const text = (s) => page.getByText(s, { exact: true });
  await page.setViewportSize({ width: 1440, height: 950 });
  await nav("Settings");
  await text("Provider and execution settings").waitFor();
  await nav("New investigation");
  const scenario = page.getByLabel(/Sample scenario/);
  await scenario.selectOption("orders");
  await page.getByLabel(/Severity/).selectOption("Critical");
  const upload = page.locator("input[type=file]");
  await upload.setInputFiles({
    name: "invalid.log",
    mimeType: "text/plain",
    buffer: Buffer.from([0]),
  });
  await page
    .getByRole("alert")
    .getByText(/Binary file/)
    .or(page.getByText(/Binary file/))
    .first()
    .waitFor();
  await upload.setInputFiles({
    name: "orders.log",
    mimeType: "text/plain",
    buffer: Buffer.from("IndexError in order lookup"),
  });
  await page.waitForFunction(() =>
    [...document.querySelectorAll("textarea")].some((x) =>
      x.value.includes("IndexError in order lookup"),
    ),
  );
  await button("Save").click();
  await page.getByText(/Open \/ Deterministic demo/).waitFor();
  await text("Incident input").click();
  await text("IndexError in order lookup").waitFor();
  await button("Repository").click();
  await button("Import and index").click();
  await page.getByLabel("Source file").selectOption("service.py");
  await page.locator(".monaco-editor").first().waitFor();
  await page.getByPlaceholder("Search code").fill("last_order");
  await button("Retrieve").click();
  await page
    .locator("summary")
    .filter({ hasText: "last_order" })
    .first()
    .click();
  await page.getByText(/BM25 /).first().waitFor();
  await button("Investigation").click();
  await button("Run investigation").click();
  await page
    .getByText(/Resolved \/ Deterministic demo/)
    .waitFor({ timeout: 90000 });
  await text("Probable cause").waitFor();
  await shot("investigation");
  await button("Fix review").click();
  await page.locator(".monaco-diff-editor").first().waitFor();
  await shot("diff");
  await text("Unified diff").click();
  await button("Reject").click();
  await page.getByText(/service.py \/ Rejected/).waitFor();
  await button("Validation").click();
  await page.getByRole("tab", { name: "baseline" }).click();
  await page.getByText(/0 passed \/ 1 failed/).waitFor();
  await page.getByRole("tab", { name: "patched" }).click();
  await page.getByText(/1 passed \/ 0 failed/).waitFor();
  await text("Tested patch").click();
  await button("Validate in Docker").click();
  await text("2 recorded runs").waitFor({ timeout: 90000 });
  await page.getByLabel("Active incident").selectOption("1");
  await text("1 recorded runs").waitFor();
  await nav("Fix review");
  await page.locator(".monaco-diff-editor").first().waitFor();
  await nav("Investigation");
  await text("Probable cause").waitFor();
  await nav("Incidents");
  const search = page.getByPlaceholder("Search title or service");
  await search.fill("no matching title");
  await text("No matching incidents").waitFor();
  await search.fill("orders");
  await page.getByLabel("Filter severity").selectOption("Critical");
  await page.getByLabel("Filter status").selectOption("Resolved");
  assert.equal(await page.locator("button.rowitem").count(), 1);
  await page.locator("button.rowitem").first().click();
  await text("Probable cause").waitFor();
  await nav("Overview");
  await page.locator(".recharts-bar-rectangle path").first().waitFor();
  await shot("overview");
  await page.locator("button.rowitem").first().click();
  await text("Probable cause").waitFor();
  await nav("Analytics");
  await text("Live model benchmark").waitFor();
  const data = await (
    await page.request.get(process.env.SMOKE_API + "/benchmark/live")
  ).json();
  assert.equal(data.incidents, 30);
  await page
    .getByText(
      ((100 * data.strict_repairs) / data.incidents).toFixed(1) + "%",
      { exact: true },
    )
    .first()
    .waitFor();
  await shot("analytics");
  await nav("AI Code Debugger");
  await button("Paste Code").click();
  const editor = page.locator(".debug .monaco-editor").first();
  await editor.waitFor();
  await editor.click();
  await page.keyboard.type("print(missing)");
  await button("Debug Code").click();
  await page.getByText(/F821/).first().waitFor();
  const debugUpload = page.locator("input[type=file]");
  const example = {
    name: "demo.py",
    mimeType: "text/plain",
    buffer: Buffer.from("def broken(:"),
  };
  await debugUpload.first().setInputFiles(example);
  await button("Debug Code").click();
  await page.getByText("Reliability report").waitFor();
  await page
    .getByText(/Confirmed/)
    .first()
    .waitFor();
  await shot("debugger");
  await debugUpload.nth(1).setInputFiles([
    example,
    {
      ...example,
      name: "helper.py",
      buffer: Buffer.from("def twice(x): return x*2"),
    },
  ]);
  await button("helper.py").click();
  await button("Debug Code").click();
  await page
    .getByText(/Confirmed/)
    .first()
    .waitFor();
  await debugUpload.nth(2).setInputFiles({
    name: "demo.zip",
    mimeType: "application/zip",
    buffer: Buffer.from(process.env.SMOKE_ZIP, "base64"),
  });
  await button("module.py").waitFor();
  await button("Debug Code").click();
  await page.getByText(/No findings returned/).waitFor();
  const pending = page.waitForEvent("download");
  await button("Download Debugging Report").click();
  assert.equal((await pending).suggestedFilename(), "report.json");
  page.once("dialog", (d) => d.accept(process.env.SMOKE_RUN));
  await button("Open saved session").click();
  await page.getByText(/Recorded pilot replay/).waitFor();
  await page.locator(".monaco-diff-editor").first().waitFor();
  await shot("debug-repair");
  await page.getByLabel(/Run Python tests/).check();
  await button("Revalidate Fix").click();
  await page
    .getByText(/Reproduced and passed/)
    .first()
    .waitFor({ timeout: 60000 });
  await button("Approve Fix").click();
  for (const [label, file] of [
    ["Download Corrected File", "service.py"],
    ["Download Corrected Project ZIP", "corrected.zip"],
    ["Download Unified Diff", "fix.diff"],
  ]) {
    const ready = page.waitForEvent("download");
    await button(label).click();
    assert.equal((await ready).suggestedFilename(), file);
  }
  await button("Reject Fix").click();
  await button("Download Corrected File").waitFor({ state: "detached" });
  await nav("LLM vs Tracepoint");
  await page.getByText("Incomplete / no comparative conclusions").waitFor();
  await page.getByLabel("Comparison run").selectOption("pilot1");
  await page.getByText(/Pilot only \/ one development case/).waitFor();
  await page.getByRole("cell", { name: "precision", exact: true }).waitFor();
  await shot("comparison");
  await page.setViewportSize({ width: 390, height: 844 });
  for (const name of [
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
  ]) {
    await nav(name);
    await page.getByRole("heading", { name, exact: true, level: 1 }).waitFor();
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth + 1,
      ),
      name + " overflows mobile viewport",
    );
  }
  console.log("Extended dashboard checks passed");
}

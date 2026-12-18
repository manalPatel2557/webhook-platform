import { readFile } from "node:fs/promises";
import { Api, expect, ready, register, test } from "./fixtures";

test("usage shows the plan and downloads as CSV", async ({ page, watch, baseURL }) => {
  const account = await register(page, watch);
  const api = await Api.as(account, baseURL!);
  const app = (await api.post("/v1/apps", { name: "Shop" })).id;
  await api.post("/v1/event-types", { name: "invoice.paid" });
  await api.post(`/v1/apps/${app}/messages`, { event_type: "invoice.paid", data: {} });

  await page.getByRole("link", { name: "Usage", exact: true }).click();
  await ready(page, account.email);
  await expect(page.getByText(/^Plan: /)).toBeVisible();
  await expect(page.getByText(/^Messages this month \(UTC\): 1 /)).toBeVisible();

  const started = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download CSV" }).click();
  const download = await started;
  expect(download.suggestedFilename()).toBe("usage.csv");
  const [header, ...days] = (await readFile(await download.path(), "utf8")).trim().split("\r\n");
  expect(header).toBe("date,messages_accepted,delivery_attempts,bytes_delivered");
  expect(days.join("\n")).toMatch(/^\d{4}-\d{2}-\d{2},1,0,0$/m); // no endpoint, so no attempt
});

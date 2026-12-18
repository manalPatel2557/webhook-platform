import { randomUUID } from "node:crypto";
import type { Page } from "@playwright/test";
import { Api, expect, ready, RECEIVER, register, test } from "./fixtures";

const COMMON = ["kind", "filters", "ordered", "transform"];
const FIELDS = {
  http: ["url"],
  s3: ["url", "bucket", "region", "prefix", "access_key_id", "secret_access_key"],
  kafka: ["brokers", "topic", "sasl_username", "sasl_password", "tls"],
};
const S3_URL = `${RECEIVER}/s3`;
const KAFKA_URL = "kafka://203.0.114.10:9092/events"; // the API makes it from the broker and topic

async function choose(page: Page, kind: keyof typeof FIELDS): Promise<void> {
  const select = page.locator("select[name=kind]");
  await select.selectOption(kind);
  const fields = page.locator("form", { has: select }).locator("[name]");
  await expect
    .poll(() => fields.evaluateAll((all) => all.map((e) => e.getAttribute("name")).sort()))
    .toEqual([...COMMON, ...FIELDS[kind]].sort());
}

test("each kind shows its own fields, and credentials are never shown again", async ({ page, watch, baseURL }) => {
  const account = await register(page, watch);
  const api = await Api.as(account, baseURL!);
  const app = (await api.post("/v1/apps", { name: "Shop" })).id;
  const accessKey = watch.secret("the S3 access key ID", `AK${randomUUID()}`);
  const s3Secret = watch.secret("the S3 secret", `s3-${randomUUID()}`);
  const kafkaUser = watch.secret("the Kafka user", `user-${randomUUID()}`);
  const kafkaPassword = watch.secret("the Kafka password", `kafka-${randomUUID()}`);
  const credentials = [accessKey, s3Secret, kafkaUser, kafkaPassword];
  const notShown = async () => {
    const shown = await page.evaluate(() =>
      document.documentElement.outerHTML + [...document.querySelectorAll("input")].map((i) => i.value).join(" "));
    for (const value of credentials) expect(shown.includes(value), "a credential on the page").toBe(false);
  };
  const add = page.getByRole("button", { name: "Add endpoint" });
  await page.goto(`/apps/${app}`);
  await ready(page, account.email);

  await choose(page, "http");
  await page.locator("input[name=url]").fill(`${RECEIVER}/http`);
  await add.click();
  await expect(page.getByRole("link", { name: `${RECEIVER}/http` })).toBeVisible();

  await choose(page, "s3");
  await page.locator("input[name=url]").fill(S3_URL);
  await page.locator("input[name=bucket]").fill("events");
  await page.locator("input[name=access_key_id]").fill(accessKey);
  await page.locator("input[name=secret_access_key]").fill(s3Secret);
  await add.click();
  await expect(page.getByRole("link", { name: S3_URL })).toBeVisible();
  await notShown();
  await choose(page, "s3"); // the fields come back empty
  await expect(page.locator("input[name=secret_access_key]")).toHaveValue("");

  await choose(page, "kafka");
  await page.locator("input[name=brokers]").fill("203.0.114.10:9092");
  await page.locator("input[name=topic]").fill("events");
  await page.locator("input[name=sasl_username]").fill(kafkaUser);
  await page.locator("input[name=sasl_password]").fill(kafkaPassword);
  await add.click();
  await expect(page.getByRole("link", { name: KAFKA_URL })).toBeVisible();
  await notShown();

  for (const [kind, url] of [["s3", S3_URL], ["kafka", KAFKA_URL]]) {
    await page.goto(`/apps/${app}`);
    await page.getByRole("link", { name: url }).click();
    await expect(page.getByText(`Kind: ${kind}`)).toBeVisible();
    await expect(page.getByText(`The ${kind} settings and credentials cannot be shown or changed.`)).toBeVisible();
    await notShown();
  }
  const listed = JSON.stringify(await api.get(`/v1/apps/${app}/endpoints`)); // what the page was sent
  expect(listed).toContain(KAFKA_URL);
  for (const value of credentials) expect(listed.includes(value), "a credential in the API's answer").toBe(false);
});

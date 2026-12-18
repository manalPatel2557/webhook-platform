import { Api, expect, ready, register, test } from "./fixtures";

test("payload encryption stays as it was set", async ({ page, watch, baseURL }) => {
  const account = await register(page, watch);
  const api = await Api.as(account, baseURL!);
  const on = page.getByRole("button", { name: "Turn encryption on" });
  const off = page.getByRole("button", { name: "Turn encryption off" });
  await page.getByRole("link", { name: "Settings", exact: true }).click();

  await on.click();
  await expect(page.getByText("Message bodies are stored encrypted.")).toBeVisible();
  await page.reload();
  await ready(page, account.email);
  await expect(off).toBeVisible();
  expect((await api.get("/v1/tenant")).encrypt_payloads).toBe(true);

  await off.click();
  await expect(page.getByText("Message bodies are stored without encryption.")).toBeVisible();
  await page.reload();
  await expect(on).toBeVisible();
  expect((await api.get("/v1/tenant")).encrypt_payloads).toBe(false);
});

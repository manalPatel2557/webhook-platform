import { expect, ready, register, test } from "./fixtures";

test("create an event type with a schema, refuse invalid JSON, archive it", async ({ page, watch }) => {
  const { email } = await register(page, watch);
  await page.goto("/event-types");
  await ready(page, email);
  let writes = 0;
  page.on("request", (r) => { if (r.method() === "POST") writes++; });

  const name = page.getByLabel("Name", { exact: true });
  const schema = page.getByLabel(/^JSON schema/);
  const create = page.getByRole("button", { name: "Create event type" });
  const row = page.getByRole("row").filter({ hasText: "invoice.paid" });

  await name.fill("invoice.paid");
  await schema.fill("{not json");
  await create.click();
  await expect(page.locator("p.error")).toContainText("Schema is not valid JSON");
  expect(writes).toBe(0);
  await expect(row).toHaveCount(0);

  await schema.fill('{"type": "object", "required": ["amount"]}');
  await create.click();
  await expect(row).toContainText("active");
  await expect(page.locator("p.error")).toHaveCount(0);
  await expect(name).toHaveValue("");
  await row.getByText("Show", { exact: true }).click();
  await expect(row.locator("pre")).toContainText('"amount"');

  await page.getByRole("button", { name: "Archive invoice.paid" }).click();
  await expect(row).toContainText("archived");
  await expect(row.getByRole("button")).toHaveCount(0);
});

import { expect, ready, register, signIn, signOut, test } from "./fixtures";

test("register, create an application, sign out and in again", async ({ page, watch }) => {
  const account = await register(page, watch);
  await page.getByPlaceholder("Name", { exact: true }).fill("Shop");
  await page.getByRole("button", { name: "Create application" }).click();
  const shop = page.getByRole("link", { name: "Shop", exact: true });
  await expect(shop).toBeVisible();

  await signOut(page);
  await signIn(page, watch, account);
  await shop.click();
  await expect(page.getByRole("heading", { name: /^Application app_/ })).toBeVisible();
  await ready(page, account.email);
});

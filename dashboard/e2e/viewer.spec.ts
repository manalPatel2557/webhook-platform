import { Api, expect, ready, register, signIn, signOut, test } from "./fixtures";

test("an invited viewer sees no write controls, and the API refuses their writes", async ({ page, watch, browser, baseURL }) => {
  const owner = await register(page, watch);
  const api = await Api.as(owner, baseURL!);
  const app = (await api.post("/v1/apps", { name: "Shop" })).id;
  await api.post("/v1/event-types", { name: "invoice.paid" });

  const other = await browser.newContext({ baseURL });
  watch.follow(other);
  const theirs = await other.newPage();
  const viewer = await register(theirs, watch);

  // the platform does not email invitations: the owner sees the code once and passes it on
  await page.goto("/members");
  await ready(page, owner.email);
  const invite = page.locator("form", { has: page.getByRole("button", { name: "Invite", exact: true }) });
  await invite.locator("input[name=email]").fill(viewer.email);
  await invite.locator("select[name=role]").selectOption("viewer");
  await invite.getByRole("button").click();
  await expect(page.locator("p.secret")).toContainText("whi_");
  const [code] = /whi_[\w-]+/.exec(await page.locator("p.secret").innerText())!;
  watch.secret("the invitation code", code);

  watch.expectStatus(403, "/api/proxy/members/invitations"); // the members page asks; managers only
  await theirs.goto("/members");
  await ready(theirs, viewer.email);
  await theirs.getByPlaceholder(/^Invitation code/).fill(code);
  await theirs.getByRole("button", { name: "Accept invitation" }).click();
  await expect(theirs.getByRole("cell", { name: owner.email, exact: true })).toBeVisible();

  await signOut(theirs);
  await signIn(theirs, watch, viewer); // into either tenant: they belong to two now
  await theirs.getByLabel("Tenant").selectOption({ label: `${owner.tenant} (viewer)` });
  await expect(theirs.getByRole("link", { name: "Shop", exact: true })).toBeVisible();
  await ready(theirs, viewer.email);
  for (const name of ["Usage", "Settings"]) {
    await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
    await expect(theirs.getByRole("link", { name, exact: true })).toHaveCount(0);
  }

  const controls = {
    "/event-types": ["Create event type", "Edit invoice.paid", "Archive invoice.paid"],
    [`/apps/${app}`]: ["Add endpoint", "Add inbound source", "Create portal link"],
  };
  for (const [path, names] of Object.entries(controls)) {
    await page.goto(path);
    await theirs.goto(path);
    await ready(theirs, viewer.email); // the role is known from here on
    if (path === "/event-types") await expect(theirs.getByRole("cell", { name: "invoice.paid" })).toBeVisible();
    for (const name of names) {
      await expect(page.getByRole("button", { name })).toBeVisible(); // the owner has it
      await expect(theirs.getByRole("button", { name })).toHaveCount(0);
    }
  }

  // the dashboard does not hide this form: the API's 403 is what stops a viewer
  watch.expectStatus(403, "/api/proxy/apps");
  await theirs.goto("/");
  await ready(theirs, viewer.email);
  await theirs.getByPlaceholder("Name", { exact: true }).fill("Not allowed");
  await theirs.getByRole("button", { name: "Create application" }).click();
  await expect(theirs.locator("p.error")).toHaveText("This needs the applications:write scope.");
  expect((await api.get("/v1/apps")).data.map((a: { name: string }) => a.name)).toEqual(["Shop"]);
  await other.close();
});

import { expect, test } from "@playwright/test";
import { expectAccessible, mailLink, PASSWORD, register, registerAndSignIn, signIn, totp } from "./helpers";

const SHOTS = process.env.SHOTS;

test("platform admin to institution to scholar, with titles kept private", async ({ page, browser }) => {
  test.setTimeout(120_000);
  const root = page;
  await signIn(root, "root@example.org", process.env.ADMIN_PASSWORD ?? "e2e administrator passphrase");
  await expect(root.getByRole("heading", { name: "Dashboard" })).toBeVisible();

  // Administration stays locked until two-step verification is on.
  await root.goto("/admin/users");
  await expect(root.getByText("Turn on two-step verification")).toBeVisible();
  await root.goto("/settings?tab=security");
  await root.getByRole("button", { name: "Set up" }).click();
  await root.getByText("Cannot scan it?").click();
  const secret = await root.locator("code").innerText();
  await root.getByLabel("Code").fill(totp(secret));
  await root.getByRole("button", { name: "Turn on" }).click();
  const items = root.getByRole("list", { name: "Recovery codes" }).getByRole("listitem");
  await expect(items).toHaveCount(10);
  const codes = await items.allInnerTexts();
  await root.getByRole("button", { name: "I have saved them" }).click();

  await root.goto("/admin/organisations");
  await root.getByRole("button", { name: "Create organisation" }).click();
  await root.getByLabel("Name").fill("Example University");
  await root.getByLabel("Administrator’s email").fill("dean@example.org");
  await root.getByRole("button", { name: "Create and invite" }).click();
  await expect(root.getByRole("cell", { name: "Example University", exact: true })).toBeVisible();
  await expectAccessible(root);

  // The dean registers, then the invitation link carries them through sign-in to the organisation.
  const dean = await (await browser.newContext()).newPage();
  await register(dean, "dean@example.org", "Dana Dean");
  await dean.goto(await mailLink("dean@example.org", "invitation"));
  await expect(dean.getByRole("heading", { name: "Join Example University" })).toBeVisible();
  await dean.getByRole("link", { name: "Sign in" }).click();
  await dean.getByLabel("Email").fill("dean@example.org");
  await dean.getByLabel("Password").fill(PASSWORD);
  await dean.getByRole("button", { name: "Sign in" }).click();
  await dean.getByRole("button", { name: "Accept invitation" }).click();
  await expect(dean.getByRole("heading", { name: "Dashboard" })).toBeVisible();

  const enter = async (p: typeof page) => {
    await p.getByRole("button", { name: /switch organisation/ }).click();
    await p.getByRole("menuitem", { name: "Example University" }).click();
  };
  await enter(dean);
  await dean.getByRole("link", { name: "Organisation" }).click();
  await dean.getByLabel("New department").fill("Biology");
  await dean.getByRole("button", { name: "Add department" }).click();
  await expect(dean.getByText("Biology 0 members")).toBeVisible();
  await dean.getByRole("button", { name: "Invite member" }).click();
  await dean.getByLabel("Email").fill("student@example.org");
  await dean.getByLabel("Role").selectOption({ label: "Research scholar" });
  await dean.getByLabel("Department (optional)").selectOption({ label: "Biology" });
  await dean.getByRole("button", { name: "Send invitation" }).click();
  await expect(dean.getByRole("region", { name: "Open invitations" }).getByText("student@example.org")).toBeVisible();

  const student = await (await browser.newContext()).newPage();
  await registerAndSignIn(student, "student@example.org", "Sam Student");
  await student.goto(await mailLink("student@example.org", "invitation"));
  await student.getByRole("button", { name: "Accept invitation" }).click();
  await expect(student.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await enter(student);
  await student.goto("/manuscripts/new");
  await expect(student.getByText("Stored in Example University")).toBeVisible();
  await student.getByRole("textbox", { name: "Title" }).fill("Confidential thesis chapter");
  await student.getByText("Paste text").click();
  await student.getByLabel("Text", { exact: true }).fill("Private words");
  await student.getByRole("button", { name: "Add manuscript" }).click();
  await expect(student.getByRole("heading", { name: "Confidential thesis chapter" })).toBeVisible();

  // The dean sees that one manuscript exists, not what it is.
  await dean.goto("/dashboard");
  await expect(dean.getByText("Totals for Example University")).toBeVisible();
  await expect(dean.locator("dl").first()).toContainText("Manuscripts1");
  await expect(dean.getByText("Confidential thesis chapter")).toHaveCount(0);
  await expect(dean.getByRole("link", { name: "Manuscripts", exact: true })).toHaveCount(0);
  await dean.getByRole("button", { name: /Notifications, 1 unread/ }).click();
  await expect(dean.getByText("Sam Student joined Example University")).toBeVisible();
  await dean.keyboard.press("Escape");
  await dean.goto("/organisation");
  await expect(dean.getByRole("cell", { name: "Uploaded a manuscript" })).toBeVisible();
  await expectAccessible(dean);
  if (SHOTS) await dean.screenshot({ path: `${SHOTS}/organisation.png`, fullPage: true });

  // Removal takes effect on the student's next request.
  await dean.getByRole("button", { name: "Remove Sam Student" }).click();
  await dean.getByRole("button", { name: "Remove member" }).click();
  await expect(dean.getByRole("cell", { name: /Sam Student/ }).first()).toBeHidden();
  await student.reload();
  await expect(student.getByText("This could not be loaded")).toBeVisible();

  // Signing in again needs the second factor; a recovery code works.
  await root.goto("/admin/system");
  await expect(root.getByText("Working")).toHaveCount(4);
  if (SHOTS) await root.screenshot({ path: `${SHOTS}/system.png`, fullPage: true });
  await root.getByRole("button", { name: "Your account" }).click();
  await root.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(root).toHaveURL(/login/);
  await signIn(root, "root@example.org", process.env.ADMIN_PASSWORD ?? "e2e administrator passphrase");
  await root.getByLabel("Code").fill(codes[0]!);
  await root.getByRole("button", { name: "Continue" }).click();
  await expect(root.getByRole("link", { name: "Audit log" })).toBeVisible();
});

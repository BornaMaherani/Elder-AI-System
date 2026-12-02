import { expect, test } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";

const password = "Elder-test-1846!";
const family = "/dashboard/family";
const manager = "/dashboard/center_manager";
const caregiver = "/dashboard/caregiver";
const token = () => randomUUID().slice(0, 8);
const input = (page: Page, name: string) => page.locator(`[name="${name}"]`);
const persian = new Intl.NumberFormat("fa-IR", { useGrouping: false });

async function screenshot(page: Page, name: string) {
  const output = process.env.KAN26_SCREENSHOTS;
  if (!output) return;
  await mkdir(output, { recursive: true });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(output, `${name}.png`), animations: "disabled" });
}

async function register(request: APIRequestContext, role: string, username: string, full_name: string) {
  const response = await request.post("/api/auth/register", { data: { username, password, role, full_name } });
  expect(response.status(), await response.text()).toBe(201);
}

async function login(page: Page, username: string, base: string) {
  await page.goto("/login");
  await input(page, "username").fill(username);
  await input(page, "password").fill(password);
  await page.getByRole("button", { name: "ورود", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${base}$`));
}

async function confirm(page: Page, action: string, reason?: string) {
  await page.getByRole("button", { name: action, exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  if (reason) await dialog.locator("[name=reason]").fill(reason);
  await dialog.getByRole("button", { name: "تأیید", exact: true }).click();
  await expect(dialog).not.toBeVisible();
}

test("all three roles coordinate care with the real API", async ({ browser, page, request, baseURL }) => {
  const unique = token();
  const familyUser = `family_${unique}`;
  const managerUser = `manager_${unique}`;
  const caregiverUser = `caregiver_${unique}`;
  const managerPage = await browser.newPage({ baseURL, viewport: { width: 1280, height: 900 }, locale: "fa-IR" });
  await managerPage.goto("/register");
  await managerPage.getByRole("radio", { name: "مسئول مرکز" }).check();
  await input(managerPage, "full_name").fill("مدیر نمونه");
  await input(managerPage, "username").fill(managerUser);
  await input(managerPage, "password").fill(password);
  await input(managerPage, "manager_registration_code").fill(process.env.ELDER_TEST_MANAGER_CODE!);
  await managerPage.getByRole("button", { name: "ساخت حساب کاربری" }).click();
  await expect(managerPage).toHaveURL(/\/login$/);
  await login(managerPage, managerUser, manager);
  await managerPage.getByRole("link", { name: "ثبت مراقب جدید" }).click();
  await input(managerPage, "full_name").fill("ندا مراقب نمونه");
  await input(managerPage, "username").fill(caregiverUser);
  await input(managerPage, "password").fill(password);
  await input(managerPage, "phone").fill("۰۹۱۲۰۰۰۰۰۰۰");
  await input(managerPage, "approx_zone").fill("ونک");
  await input(managerPage, "experience_years").fill("۵");
  await input(managerPage, "skills").fill("همراهی سالمند، برنامه روزانه");
  await input(managerPage, "available_slots").fill("شنبه صبح، یکشنبه عصر، دوشنبه صبح");
  await managerPage.getByRole("button", { name: "ثبت مراقب", exact: true }).click();
  await expect(managerPage.getByRole("heading", { name: "ندا مراقب نمونه", level: 1 })).toBeVisible();
  const caregiverId = new URL(managerPage.url()).pathname.split("/").at(-1);
  await managerPage.getByRole("link", { name: "ویرایش مراقب" }).click();
  await input(managerPage, "skills").fill("همراهی سالمند، برنامه روزانه، پیاده‌روی");
  await managerPage.getByRole("button", { name: "ذخیرهٔ تغییرات" }).click();
  await expect(managerPage.getByText("همراهی سالمند، برنامه روزانه، پیاده‌روی")).toBeVisible();
  await managerPage.getByRole("link", { name: "ویرایش زمان‌های آزاد" }).click();
  await input(managerPage, "available_slots").fill("شنبه صبح، یکشنبه عصر، دوشنبه صبح، سه‌شنبه عصر");
  await managerPage.getByRole("button", { name: "ذخیرهٔ زمان‌های آزاد" }).click();
  await expect(managerPage.getByRole("status").filter({ hasText: "زمان‌های آزاد ذخیره شد" })).toBeVisible();

  await page.goto("/");
  await screenshot(page, "welcome-mobile");
  await page.getByRole("link", { name: "ساخت حساب کاربری جدید" }).click();
  await screenshot(page, "register-mobile");
  await input(page, "full_name").fill("سارا نمونه");
  await input(page, "username").fill(familyUser);
  await input(page, "password").fill(password);
  await page.getByRole("button", { name: "ساخت حساب کاربری" }).click();
  await expect(page.getByText("حساب شما ساخته شد", { exact: false })).toBeVisible();
  await screenshot(page, "login-mobile");
  await login(page, familyUser, family);
  await page.goto(`${family}/profiles/new`);
  await page.getByRole("button", { name: "ثبت پرونده" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(input(page, "full_name")).toBeFocused();
  await input(page, "full_name").fill("محمود نمونه");
  await input(page, "age").fill("۷۸");
  await input(page, "daily_routine").fill("قدم زدن عصرگاهی");
  await input(page, "phone").fill("نامعتبر");
  await page.getByRole("button", { name: "ثبت پرونده" }).click();
  await expect(page.getByRole("alert")).toContainText("شماره تماس معتبر");
  await input(page, "phone").fill("۰۹۱۲۰۰۰۰۰۰۱");
  let releaseProfile!: () => void;
  const pendingProfile = new Promise<void>((resolve) => { releaseProfile = resolve; });
  let profileWrites = 0;
  await page.route("**/api/profiles", async (route) => {
    if (route.request().method() === "POST") {
      profileWrites += 1;
      await pendingProfile;
    }
    await route.continue();
  });
  await page.getByRole("button", { name: "ثبت پرونده" }).click();
  try {
    await expect(page.getByRole("button", { name: "ثبت پرونده" })).toBeDisabled();
    await page.locator("form").evaluate((form: HTMLFormElement) => form.requestSubmit());
    await expect.poll(() => profileWrites).toBe(1);
  } finally {
    releaseProfile();
  }
  await expect(page.getByRole("heading", { name: "محمود نمونه", level: 1 })).toBeVisible();
  await page.unroute("**/api/profiles");
  expect(profileWrites).toBe(1);
  const profilePath = new URL(page.url()).pathname;
  await page.getByRole("link", { name: "ویرایش پرونده" }).click();
  await input(page, "care_needs").fill("همراهی در پیاده‌روی");
  await page.getByRole("button", { name: "ذخیرهٔ تغییرات" }).click();
  await expect(page).toHaveURL(new RegExp(profilePath + "$"));
  await page.reload();
  await expect(page.getByText("همراهی در پیاده‌روی")).toBeVisible();
  await page.getByRole("button", { name: "افزودن مخاطب" }).click();
  await page.locator("dialog [name=phone]").fill("۰۹۱۲۰۰۰۰۰۰۲");
  await page.getByRole("button", { name: "ذخیرهٔ مخاطب" }).click();
  await expect(page.locator("bdi").filter({ hasText: "09120000002" })).toBeVisible();
  await screenshot(page, "profile-mobile");
  await page.goto(`${family}/profiles`);
  await expect(page.getByRole("link", { name: /محمود نمونه/ })).toBeVisible();
  await screenshot(page, "profiles-mobile");

  await page.getByRole("link", { name: "خدمات", exact: true }).click();
  await expect(page.getByRole("heading", { name: "یافتن مراقب", level: 1 })).toBeFocused();
  await input(page, "q").fill("بی‌نتیجه");
  await expect(input(page, "q")).toHaveValue("بی‌نتیجه");
  await page.getByRole("button", { name: "جست‌وجوی مراقب" }).click();
  await expect(page.getByText("مراقب منطبق با جست‌وجو پیدا نشد")).toBeVisible();
  await input(page, "skill").fill("همراهی سالمند");
  await input(page, "q").fill("ندا");
  await input(page, "approx_zone").fill("ونک");
  await page.getByText("بازهٔ دقیق تاریخ و ساعت", { exact: true }).click();
  const bookingDate = "۱۴۱۰/۰۱/۰۲";
  await input(page, "start_date").fill(bookingDate);
  await input(page, "start_time").fill("۹:۰۰");
  await input(page, "end_date").fill(bookingDate);
  await input(page, "end_time").fill("۱۲:۰۰");
  await page.getByRole("button", { name: "جست‌وجوی مراقب" }).click();
  await expect(page.getByRole("link", { name: /ندا مراقب نمونه/ })).toBeVisible();
  await screenshot(page, "search-mobile");
  await page.getByRole("link", { name: /ندا مراقب نمونه/ }).click();
  await expect(page.getByText("09120000000")).toHaveCount(0);
  await page.getByRole("link", { name: "ثبت درخواست خدمت" }).click();
  const editor = page.url();

  async function book(slot: string) {
    await page.goto(editor);
    await input(page, "scheduled_slot").selectOption(slot);
    await page.getByRole("button", { name: "ارسال درخواست" }).click();
    await expect(page.getByRole("heading", { name: /^درخواست خدمت /, level: 1 })).toBeVisible();
    return new URL(page.url()).pathname.split("/").at(-1);
  }

  const acceptedId = await book("شنبه صبح");
  const rejectedId = await book("یکشنبه عصر");
  const cancelledId = await book("دوشنبه صبح");
  const conflictId = await book("شنبه صبح");
  const caregiverPage = await browser.newPage({ baseURL, viewport: { width: 768, height: 900 }, locale: "fa-IR" });
  await login(caregiverPage, caregiverUser, caregiver);
  await expect(caregiverPage.getByText(/درخواست خدمت جدید/)).toBeVisible();
  await caregiverPage.goto(`${caregiver}/requests/${acceptedId}`);
  await confirm(caregiverPage, "پذیرش درخواست");
  await expect(caregiverPage.locator(".status")).toHaveText("پذیرفته شده");
  await caregiverPage.goto(`${caregiver}/schedule`);
  await expect(caregiverPage.getByRole("link", { name: /محمود نمونه/ })).toBeVisible();
  await screenshot(caregiverPage, "schedule-tablet");

  await page.goto(`${profilePath}`);
  await page.getByRole("link", { name: "افزودن وظیفه" }).click();
  await input(page, "title").fill("همراهی صبحگاهی");
  await input(page, "task_type").selectOption("walk");
  await input(page, "assigned_caregiver_id").selectOption(String(caregiverId));
  await input(page, "time").fill("00:00");
  await page.getByRole("button", { name: "ثبت وظیفه", exact: true }).click();
  await expect(page.getByRole("heading", { name: "همراهی صبحگاهی", level: 1 })).toBeVisible();
  const taskId = new URL(page.url()).pathname.split("/").at(-1);
  await caregiverPage.goto(`${caregiver}/tasks`);
  await expect(caregiverPage.getByRole("link", { name: /همراهی صبحگاهی/ })).toBeVisible();
  await screenshot(caregiverPage, "assigned-tablet");
  await caregiverPage.getByRole("link", { name: /همراهی صبحگاهی/ }).click();
  await expect(caregiverPage.getByText("همراهی در پیاده‌روی")).toBeVisible();
  await expect(caregiverPage.getByText("09120000001")).toHaveCount(0);
  await input(caregiverPage, "status").selectOption("Needs Follow-up");
  await caregiverPage.getByRole("button", { name: "ثبت وضعیت" }).click();
  await expect(caregiverPage.locator(".status")).toHaveText("نیازمند پیگیری");
  await page.reload();
  await expect(page.locator(".status")).toHaveText("نیازمند پیگیری");
  await caregiverPage.goto(caregiver);
  await expect(caregiverPage.getByRole("link", { name: /همراهی صبحگاهی/ })).toBeVisible();
  await expect(caregiverPage.getByRole("heading", { name: /محمود نمونه/ })).toBeVisible();
  await screenshot(caregiverPage, "caregiver-tablet");
  await caregiverPage.setViewportSize({ width: 390, height: 844 });
  await screenshot(caregiverPage, "caregiver-mobile");
  await caregiverPage.setViewportSize({ width: 768, height: 900 });
  await page.goto(`${family}/tasks`);
  await expect(page.getByRole("link", { name: /همراهی صبحگاهی/ })).toBeVisible();
  await screenshot(page, "tasks-mobile");

  await caregiverPage.goto(`${caregiver}/tasks/new`);
  await input(caregiverPage, "title").fill("یادآوری نمونه");
  await input(caregiverPage, "medication_name").fill("داروی ثبت‌شده نمونه");
  await input(caregiverPage, "time").fill("00:01");
  await caregiverPage.getByRole("button", { name: "ثبت وظیفه", exact: true }).click();
  await expect(caregiverPage.getByRole("heading", { name: "یادآوری نمونه", level: 1 })).toBeVisible();
  await caregiverPage.goto(`${caregiver}/availability`);
  await input(caregiverPage, "available_slots").fill("یکشنبه عصر، دوشنبه صبح، سه‌شنبه عصر");
  await caregiverPage.getByRole("button", { name: "ذخیرهٔ زمان‌های آزاد" }).click();
  await expect(caregiverPage.getByRole("status").filter({ hasText: "زمان‌های آزاد ذخیره شد" })).toBeVisible();

  await caregiverPage.goto(`${caregiver}/requests/${conflictId}`);
  await caregiverPage.getByRole("button", { name: "پذیرش درخواست" }).click();
  await caregiverPage.getByRole("dialog").getByRole("button", { name: "تأیید" }).click();
  await expect(caregiverPage.getByRole("dialog").getByRole("alert")).toContainText("قبلاً رزرو شده است");
  await caregiverPage.keyboard.press("Escape");
  await expect(caregiverPage.getByRole("dialog")).not.toBeVisible();
  await expect(caregiverPage.getByRole("button", { name: "پذیرش درخواست" })).toBeFocused();
  await caregiverPage.goto(`${caregiver}/requests/${rejectedId}`);
  await confirm(caregiverPage, "رد درخواست", "عدم امکان حضور");
  await expect(caregiverPage.locator(".status").first()).toHaveText("رد شده");
  await page.goto(`${family}/requests/${cancelledId}`);
  await page.getByRole("button", { name: "لغو درخواست" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  expect(await page.getByRole("dialog").evaluate((dialog) => getComputedStyle(dialog).bottom)).toBe("0px");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await confirm(page, "لغو درخواست");
  await expect(page.locator(".status").first()).toHaveText("لغو شده");

  await caregiverPage.goto(`${caregiver}/requests/${acceptedId}`);
  const caregiverJwt = await caregiverPage.evaluate(() => localStorage.getItem("access_token"));
  const invalid = await request.patch(`/api/care-requests/${acceptedId}/status`, {
    headers: { Authorization: `Bearer ${caregiverJwt}` }, data: { status: "Completed" },
  });
  expect(invalid.status()).toBe(400);
  await expect(caregiverPage.getByRole("button", { name: "پایان خدمت" })).toHaveCount(0);
  await confirm(caregiverPage, "شروع خدمت");
  await expect(caregiverPage.locator(".status")).toHaveText("در حال انجام");
  await confirm(caregiverPage, "پایان خدمت");
  await expect(caregiverPage.locator(".status")).toHaveText("پایان یافته");

  await page.goto(`${family}/requests/${acceptedId}`);
  await expect(page.locator(".status")).toHaveText("پایان یافته");
  await screenshot(page, "request-mobile");
  await managerPage.goto(`${manager}/requests/${acceptedId}`);
  await expect(managerPage.getByRole("heading", { name: `درخواست خدمت ${persian.format(Number(acceptedId))}` })).toBeVisible();
  await expect(managerPage.getByRole("button", { name: /شروع خدمت|پذیرش درخواست/ })).toHaveCount(0);
  await managerPage.goto(`${manager}/schedules/${caregiverId}`);
  await expect(managerPage.getByRole("link", { name: /محمود نمونه/ })).toBeVisible();
  await managerPage.goto(manager);
  await expect(managerPage.getByRole("link", { name: /مراقب فعال مرکز/ })).toBeVisible();
  await screenshot(managerPage, "manager-desktop");
  await managerPage.setViewportSize({ width: 390, height: 844 });
  await screenshot(managerPage, "manager-mobile");
  await managerPage.setViewportSize({ width: 1280, height: 900 });
  await managerPage.goto(`${manager}/caregivers`);
  await expect(managerPage.getByRole("link", { name: /ندا مراقب نمونه/ })).toBeVisible();
  await screenshot(managerPage, "directory-desktop");

  await page.goto(family);
  await expect(page.getByRole("heading", { name: "محمود نمونه", level: 2 })).toBeVisible();
  await expect(page.getByRole("link", { name: /همراهی صبحگاهی/ })).toBeVisible();
  for (const width of [360, 390, 430, 768, 1280, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    expect(await page.evaluate(() => getComputedStyle(document.documentElement).direction)).toBe("rtl");
    await expect(page.locator("html")).toHaveAttribute("lang", "fa");
    expect(await page.evaluate(async () => {
      await document.fonts.ready;
      return [...document.fonts].some((font) => font.family.includes("Vazirmatn") && font.status === "loaded");
    })).toBe(true);
    const nav = await page.getByRole("navigation", { name: "ناوبری اصلی" }).boundingBox();
    if (width >= 768) expect(nav!.x).toBeGreaterThan(width - 240);
    else expect(nav!.y).toBeGreaterThan(800);
    if ([390, 768, 1280].includes(width)) await screenshot(page, `family-${width}`);
  }

  const outsider = `outsider_${unique}`;
  await register(request, "family", outsider, "خانواده دوم");
  const outsiderPage = await browser.newPage({ baseURL });
  await login(outsiderPage, outsider, family);
  await outsiderPage.goto(profilePath);
  await expect(outsiderPage.getByRole("alert")).toContainText("مجوز دسترسی");
  await outsiderPage.goto(`${family}/tasks/${taskId}`);
  await expect(outsiderPage.getByRole("alert")).toContainText("مجوز دسترسی");
  await outsiderPage.close();
  await caregiverPage.close();
  await managerPage.close();
});

test("authentication, network errors, retry, logout, and reduced motion", async ({ page, request, context }) => {
  const username = `login_${token()}`;
  const locked = `lock_${token()}`;
  await register(request, "family", username, "کاربر آزمایشی");
  await register(request, "family", locked, "حساب آزمایشی قفل");
  await page.goto(`${manager}/caregivers`);
  await expect(page).toHaveURL(/\/login$/);
  await input(page, "username").fill(locked);
  await input(page, "password").fill("wrong-pass");
  for (let attempt = 1; attempt <= 6; attempt += 1) {
    const response = page.waitForResponse((response) => response.url().endsWith("/auth/login"));
    await page.getByRole("button", { name: "ورود", exact: true }).click();
    expect((await response).status()).toBe(attempt === 6 ? 423 : 401);
    await expect(page.getByRole("alert")).toContainText(attempt === 6 ? "قفل شد" : "معتبر نیست");
  }

  await login(page, username, family);
  await page.goto(manager);
  await expect(page.getByRole("heading", { name: "دسترسی محدود است" })).toBeVisible();
  await page.getByRole("link", { name: "بازگشت به خانه" }).click();
  await page.reload();
  await expect(page.getByRole("heading", { name: /سلام کاربر آزمایشی/ })).toBeVisible();
  let failNetwork = true;
  await page.route("**/api/profiles", (route) => failNetwork ? route.abort() : route.continue());
  await page.getByRole("link", { name: "عزیزان من" }).click();
  await expect(page.getByRole("alert")).toContainText("ارتباط با سرور برقرار نشد");
  failNetwork = false;
  await page.getByRole("button", { name: "تلاش دوباره" }).click();
  await expect(page.getByText("هنوز پرونده‌ای ثبت نشده است")).toBeVisible();
  await page.unroute("**/api/profiles");

  await page.route("**/api/profiles", (route) => route.fulfill({ status: 500, json: { detail: "Server failure" } }));
  await page.reload();
  await expect(page.getByRole("alert")).toContainText("سرور نتوانست درخواست");
  await page.unroute("**/api/profiles");
  await page.getByRole("link", { name: "حساب من" }).click();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.getByRole("button", { name: "خروج از حساب", exact: true }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((element) => parseFloat(getComputedStyle(element).animationDuration))).toBeLessThan(0.001);
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(page.getByRole("button", { name: "خروج از حساب", exact: true })).toBeFocused();
  const secondTab = await context.newPage();
  await secondTab.goto(family);
  await expect(secondTab.getByRole("heading", { name: /سلام کاربر آزمایشی/ })).toBeVisible();
  await page.getByRole("button", { name: "خروج از حساب", exact: true }).click();
  await dialog.getByRole("button", { name: "خروج", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(secondTab).toHaveURL(/\/login$/);
  await secondTab.close();
  expect(await page.evaluate(() => localStorage.getItem("access_token"))).toBeNull();

  await page.evaluate(() => localStorage.setItem("access_token", "expired-test-token"));
  await page.reload();
  await expect(page.getByRole("status")).toContainText("نشست شما پایان یافته است");
});

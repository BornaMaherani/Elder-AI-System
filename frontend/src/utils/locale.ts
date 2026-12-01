import type { RequestStatus, TaskStatus, TaskType, UserRole } from "../types/api";

export const roles: Record<UserRole, string> = {
  family: "خانواده", caregiver: "مراقب", center_manager: "مسئول مرکز",
};
export const taskStatuses: Record<TaskStatus, string> = {
  Pending: "در انتظار انجام", Completed: "انجام شده", Missed: "انجام نشده", "Needs Follow-up": "نیازمند پیگیری",
};
export const requestStatuses: Record<RequestStatus, string> = {
  Submitted: "در انتظار پذیرش", Confirmed: "پذیرفته شده", "In Progress": "در حال انجام",
  Completed: "پایان یافته", Rejected: "رد شده", Cancelled: "لغو شده",
};
export const taskTypes: Record<TaskType, string> = {
  medication: "یادآوری دارو", meal: "تغذیه", walk: "پیاده‌روی", visit: "ملاقات", routine: "فعالیت روزمره",
};

const zone = "Asia/Tehran";
const fa = new Intl.NumberFormat("fa-IR");
const day = new Intl.DateTimeFormat("fa-IR", { dateStyle: "long", timeZone: zone });
const clock = new Intl.DateTimeFormat("fa-IR", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: zone });
const gregorian = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: zone });
const persian = new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-latn", {
  year: "numeric", month: "2-digit", day: "2-digit", timeZone: zone,
});
const dayMs = 86_400_000;

export const number = (value: number) => fa.format(value);
export const showDate = (value: string | Date) => day.format(new Date(value));
export const showTime = (value: string) => clock.format(new Date(value));
export const ascii = (value: string) => value.replace(/[۰-۹٠-٩]/g, (digit) => String(digit.charCodeAt(0) % 16));
export const localPhone = (value: string) => ascii(value).replace(/[\s()-]/g, "");

function dateKey(format: Intl.DateTimeFormat, date: Date) {
  const values = Object.fromEntries(format.formatToParts(date).map(({ type, value }) => [type, value]));
  return `${values.year}-${values.month}-${values.day}`;
}

export const today = () => dateKey(gregorian, new Date());
export const jalali = (iso: string) => dateKey(persian, new Date(`${iso.slice(0, 10)}T12:00:00Z`))
  .replaceAll("-", "/").replace(/[0-9]/g, (digit) => "۰۱۲۳۴۵۶۷۸۹"[Number(digit)]);
export const nowJalali = () => jalali(today());

export function isoDate(raw: string): string {
  const input = ascii(raw.trim()).replaceAll("-", "/");
  const parts = /^(\d{4})\/(\d{1,2})\/(\d{1,2})$/.exec(input);
  if (!parts) throw new Error("تاریخ شمسی را به صورت سال/ماه/روز وارد کنید.");
  const [, yr, mo, dy] = parts;
  const target = `${yr}-${mo.padStart(2, "0")}-${dy.padStart(2, "0")}`;
  if (+yr < 1300 || +yr > 1500) throw new Error("سال شمسی باید بین ۱۳۰۰ و ۱۵۰۰ باشد.");
  // Search the single Gregorian year boundary that contains this Persian year.
  let start = Math.floor(Date.UTC(+yr + 621, 2, 18) / dayMs);
  let end = Math.floor(Date.UTC(+yr + 622, 2, 24) / dayMs);
  while (start <= end) {
    const middle = Math.floor((start + end) / 2);
    const date = new Date(middle * dayMs + dayMs / 2);
    const key = dateKey(persian, date);
    if (key === target) return dateKey(gregorian, date);
    if (key < target) start = middle + 1;
    else end = middle - 1;
  }
  throw new Error("تاریخ شمسی واردشده معتبر نیست.");
}

export function tehranDateTime(date: string, time: string) {
  const civil = isoDate(date);
  const enteredTime = ascii(time);
  if (!/^(?:\d|[01]\d|2[0-3]):[0-5]\d$/.test(enteredTime)) throw new Error("ساعت را به صورت ساعت:دقیقه وارد کنید.");
  const localTime = enteredTime.padStart(5, "0");
  const utcGuess = new Date(`${civil}T${localTime}:00Z`);
  const offsetText = new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "longOffset" })
    .formatToParts(utcGuess).find((part) => part.type === "timeZoneName")?.value;
  return new Date(`${civil}T${localTime}:00${offsetText?.slice(3) || "Z"}`).toISOString();
}

export function tehranFields(value: string) {
  const date = new Date(value);
  return { date: jalali(dateKey(gregorian, date)), time: clock.format(date) };
}

const API_BASE = (import.meta.env.VITE_API_URL ?? "/api").replace(/\/$/, "");
export const sessionExpiredEvent = "elder:session-expired";

const errors: Record<number, string> = {
  400: "انجام این عملیات ممکن نیست.",
  401: "برای ادامه دوباره وارد حساب کاربری شوید.",
  403: "شما به این بخش دسترسی ندارید.",
  404: "اطلاعات مورد نظر پیدا نشد.",
  409: "این عملیات با اطلاعات فعلی تداخل دارد.",
  422: "اطلاعات واردشده را بررسی کنید.",
  423: "حساب کاربری موقتاً قفل شده است.",
};

const fields: Record<string, string> = {
  full_name: "نام و نام خانوادگی", username: "نام کاربری", password: "رمز عبور", phone: "شماره تماس",
  age: "سن", contacts: "مخاطب مسئول", skills: "مهارت‌ها", available_slots: "زمان‌های آزاد", title: "عنوان",
  approx_zone: "محدوده", due_time: "تاریخ و ساعت انجام", scheduled_slot: "بازهٔ خدمت", experience_years: "سابقه",
  manager_registration_code: "کد ثبت‌نام مسئول مرکز",
};

export class ApiError extends Error {
  readonly status: number;
  readonly field?: string;

  constructor(status: number, message: string, field?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.field = field;
  }
}

export function query(path: string, params: Record<string, string | number | boolean | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  return search.size ? `${path}?${search}` : path;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const publicAuth = path === "/auth/login" || path === "/auth/register";
  const token = publicAuth ? null : localStorage.getItem("access_token");
  if (options.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, "ارتباط با سرور برقرار نشد. دوباره تلاش کنید.");
  }
  if (!response.ok) {
    const { status } = response;
    const body = await response.json().catch(() => ({}));
    const detail: unknown = body.detail;
    if (status === 401 && token && token === localStorage.getItem("access_token")) {
      window.dispatchEvent(new Event(sessionExpiredEvent));
    }
    const field = Array.isArray(detail) ? detail[0]?.loc?.filter((part: unknown) => typeof part === "string").slice(1).at(-1) : undefined;
    const localized = typeof detail === "string" && Array.from(detail).some((char) => char >= "آ" && char <= "ی");
    const fallback = errors[status] ?? "سرور نتوانست درخواست را انجام دهد. دوباره تلاش کنید.";
    const message = localized ? detail : fields[field] ? `مقدار «${fields[field]}» را بررسی کنید.` : fallback;
    throw new ApiError(status, message, field);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function write<T>(path: string, method: "POST" | "PUT" | "PATCH" | "DELETE", body?: unknown) {
  return apiRequest<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
}

import { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { ApiError, apiRequest } from "../services/apiClient";

function RbacProbeButton() {
  const [result, setResult] = useState<string | null>(null);

  const testCenterEndpoint = async () => {
    try {
      const data = await apiRequest<{ metrics: { total_requests: number } }>(
        "/center/analytics-report"
      );
      setResult(
        `200 OK — دسترسی مجاز (تعداد کل درخواست‌ها: ${data.metrics.total_requests})`
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setResult(`HTTP ${err.status} — ${err.message}`);
      } else {
        setResult("خطای غیرمنتظره در ارتباط با سرور");
      }
    }
  };

  return (
    <div style={{ marginTop: 16 }}>
      <button type="button" onClick={testCenterEndpoint} style={{ padding: "8px 14px" }}>
        تست کنترل دسترسی سمت سرور (/api/center/analytics-report)
      </button>
      {result && <p style={{ marginTop: 8, fontWeight: "bold" }}>{result}</p>}
    </div>
  );
}

export function FamilyDashboard() {
  const { user, logout } = useAuth();
  return (
    <div dir="rtl" style={{ padding: 24, fontFamily: "Tahoma, sans-serif", fontSize: 15 }}>
      <h2>داشبورد خانواده — خوش آمدید {user?.full_name}</h2>
      <ul>
        <li>مدیریت پروفایل سالمند و مخاطبین اضطراری</li>
        <li>ثبت نیاز مراقبتی به زبان طبیعی و دریافت پیشنهاد هوشمند مراقب</li>
        <li>تعریف وظایف روزانه و مشاهده خلاصه هوشمند گزارش‌ها</li>
      </ul>
      <RbacProbeButton />
      <button type="button" onClick={logout} style={{ marginTop: 16, padding: "8px 16px" }}>
        خروج امن
      </button>
    </div>
  );
}

export function CaregiverDashboard() {
  const { user, logout } = useAuth();
  return (
    <div dir="rtl" style={{ padding: 24, fontFamily: "Tahoma, sans-serif", fontSize: 15 }}>
      <h2>داشبورد مراقب — خوش آمدید {user?.full_name}</h2>
      <ul>
        <li>بررسی و پذیرش درخواست‌های خدمت و مشاهده تقویم کاری</li>
        <li>ثبت وضعیت اجرای وظایف روزانه (انجام شده / نیازمند پیگیری)</li>
        <li>ثبت گزارش روزانه مراقبت</li>
      </ul>
      <RbacProbeButton />
      <button type="button" onClick={logout} style={{ marginTop: 16, padding: "8px 16px" }}>
        خروج امن
      </button>
    </div>
  );
}

export function CenterManagerDashboard() {
  const { user, logout } = useAuth();
  return (
    <div dir="rtl" style={{ padding: 24, fontFamily: "Tahoma, sans-serif", fontSize: 15 }}>
      <h2>داشبورد مسئول مرکز مراقبتی — خوش آمدید {user?.full_name}</h2>
      <ul>
        <li>مدیریت پروفایل، مهارت‌ها و محدوده مکانی تقریبی مراقبان</li>
        <li>پایش آماری درخواست‌ها و میانگین رضایت خانواده‌ها</li>
        <li>مشاهده تحلیل هوشمند نقاط قوت، ضعف و مشکلات پرتکرار</li>
      </ul>
      <RbacProbeButton />
      <button type="button" onClick={logout} style={{ marginTop: 16, padding: "8px 16px" }}>
        خروج امن
      </button>
    </div>
  );
}

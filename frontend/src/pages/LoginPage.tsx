import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/apiClient";
import type { UserRole } from "../types/api";

export function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const [isRegister, setIsRegister] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [role, setRole] = useState<UserRole>("family");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (isRegister) {
        await register({
          username,
          password,
          role,
          full_name: fullName,
          phone: phone || undefined,
        });
      }
      const loggedInUser = await login(username, password);
      navigate(`/dashboard/${loggedInUser.role}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "خطا در ارتباط با سرور");
    } finally {
      setSubmitting(false);
    }
  };

  const inputStyle = {
    width: "100%",
    padding: "10px",
    marginBottom: "12px",
    fontSize: "15px",
    boxSizing: "border-box" as const,
  };

  return (
    <main
      dir="rtl"
      style={{
        maxWidth: 440,
        margin: "3rem auto",
        padding: "24px",
        border: "1px solid #d0d7de",
        borderRadius: 10,
        fontFamily: "Tahoma, sans-serif",
        fontSize: "15px",
      }}
    >
      <h2 style={{ marginTop: 0 }}>
        {isRegister
          ? "ثبت‌نام در اکوسیستم مراقبت خانگی"
          : "ورود به سامانه مراقبت خانگی"}
      </h2>

      {error && (
        <div
          role="alert"
          style={{
            background: "#ffebe9",
            color: "#b00020",
            padding: "10px",
            borderRadius: 6,
            marginBottom: "12px",
          }}
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit}>
        {isRegister && (
          <>
            <label htmlFor="fullName">نام و نام خانوادگی</label>
            <input
              id="fullName"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
              minLength={2}
              style={inputStyle}
            />

            <label htmlFor="phone">شماره تماس (اختیاری)</label>
            <input
              id="phone"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="09120000000"
              style={inputStyle}
            />

            <label htmlFor="role">نقش کاربری</label>
            <select
              id="role"
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
              style={inputStyle}
            >
              <option value="family">خانواده (Family)</option>
              <option value="caregiver">مراقب (Caregiver)</option>
              <option value="center_manager">مسئول مرکز (Center Manager)</option>
            </select>
          </>
        )}

        <label htmlFor="username">نام کاربری</label>
        <input
          id="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
          minLength={3}
          style={inputStyle}
        />

        <label htmlFor="password">رمز عبور (حداقل ۸ کاراکتر)</label>
        <input
          id="password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={8}
          style={inputStyle}
        />

        <button
          type="submit"
          disabled={submitting}
          style={{
            width: "100%",
            padding: "12px",
            fontSize: "15px",
            cursor: "pointer",
          }}
        >
          {submitting
            ? "لطفاً صبر کنید..."
            : isRegister
              ? "ایجاد حساب و ورود"
              : "ورود"}
        </button>
      </form>

      <button
        type="button"
        onClick={() => {
          setError(null);
          setIsRegister(!isRegister);
        }}
        style={{ marginTop: 14, width: "100%", padding: "8px", cursor: "pointer" }}
      >
        {isRegister ? "حساب کاربری دارید؟ ورود" : "ثبت‌نام کاربر جدید"}
      </button>
    </main>
  );
}

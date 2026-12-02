import { useState } from "react";
import { ArrowRight, Eye, EyeOff, Heart, House, ShieldCheck, UserRound, UsersRound, HeartHandshake, LogOut } from "lucide-react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ActionForm, Brand, Field, Modal, Screen, field } from "../components/ui";
import { localPhone, roles } from "../utils/locale";
import type { UserRole } from "../types/api";

export function WelcomePage() {
  const { user } = useAuth();
  if (user) return <Navigate to={`/dashboard/${user.role}`} replace />;
  return <main className="welcome auth-wrap">
    <div className="welcome-art">
      <div className="emblem" aria-hidden="true">
        <div className="emblem-house"><House size={130} strokeWidth={1.3} /><Heart size={25} /><UsersRound size={55} strokeWidth={2} /></div>
      </div>
      <span className="welcome-brand"><Brand small />اکوسیستم هوشمند مراقبت از سالمندان</span>
    </div>
    <div className="welcome-body">
      <h1>آرامش خیال برای خانواده،<br />هماهنگی دقیق در مراقبت خانگی</h1>
      <p>برنامه‌ریزی وظایف روزانه، یافتن مراقب و پیگیری خدمات در یک فضای گرم و مطمئن.</p>
      <div className="welcome-actions">
        <Link className="btn primary" to="/login">ورود به حساب کاربری</Link>
        <Link className="btn secondary" to="/register">ساخت حساب کاربری جدید</Link>
      </div>
    </div>
  </main>;
}

export function CredentialsFields({ newAccount = false }: { newAccount?: boolean }) {
  const [visible, setVisible] = useState(false);
  return <>
    <Field name="username" label="نام کاربری" dir="ltr" autoComplete="username" spellCheck={false} required
      minLength={newAccount ? 3 : undefined} maxLength={64} pattern={newAccount ? "[A-Za-z0-9_.\\-]+" : undefined} />
    <div className="password-field">
      <Field name="password" label="رمز عبور" dir="ltr" type={visible ? "text" : "password"} required
        minLength={newAccount ? 8 : undefined} maxLength={72} autoComplete={newAccount ? "new-password" : "current-password"} />
      <button type="button" className="icon-btn password-toggle" aria-label={visible ? "پنهان کردن رمز عبور" : "نمایش رمز عبور"}
        onClick={() => setVisible((previous) => !previous)}>{visible ? <EyeOff size={19} /> : <Eye size={19} />}</button>
    </div>
  </>;
}

const roleIcons = { family: HeartHandshake, caregiver: UserRound, center_manager: ShieldCheck };

export function LoginPage({ registration = false }: { registration?: boolean }) {
  const { user, notice, login, register } = useAuth();
  const navigate = useNavigate();
  const { state } = useLocation();
  const [role, setRole] = useState<UserRole>("family");
  if (user) return <Navigate to={`/dashboard/${user.role}`} replace />;

  async function submit(data: FormData) {
    const username = field(data, "username");
    const password = String(data.get("password") ?? "");
    if (registration) {
      const phone = localPhone(field(data, "phone"));
      if (phone && !/^\+?[0-9]{8,15}$/.test(phone)) throw new Error("شماره تماس معتبر را وارد کنید.");
      if (new TextEncoder().encode(password).length > 72) throw new Error("رمز عبور را کوتاه‌تر کنید.");
      await register({
        username, password, role, full_name: field(data, "full_name"), phone: phone || undefined,
        manager_registration_code: role === "center_manager" ? field(data, "manager_registration_code") : undefined,
      });
      navigate("/login", { replace: true, state: { created: true } });
      return;
    }
    const account = await login(username, password);
    navigate(`/dashboard/${account.role}`, { replace: true });
  }
  return <main className="auth-wrap auth-page">
    <header className="auth-top"><Link className="icon-btn auth-back" to="/" aria-label="بازگشت"><ArrowRight size={20} /></Link><h1>{registration ? "ایجاد حساب کاربری" : "ورود به سامانه"}</h1></header>
    <section className="auth-panel">
      {!registration && <div className="auth-heading"><Brand small /><div><h2>خوش برگشتید</h2><p>با نام کاربری و رمز عبور خود وارد شوید.</p></div></div>}
      {!registration && state?.created && <p className="feedback success" role="status">حساب شما ساخته شد. با نام کاربری و رمز عبور وارد شوید.</p>}
      {!registration && notice && <p className="feedback warning" role="status">{notice}</p>}
      <ActionForm action={submit} submit={registration ? "ساخت حساب کاربری" : "ورود"}>
        {registration && <fieldset className="roles"><legend>نوع حساب کاربری</legend><div>
          {(Object.keys(roles) as UserRole[]).map((value) => {
            const Icon = roleIcons[value];
            return <label key={value}><input type="radio" name="role" value={value} checked={value === role} onChange={() => setRole(value)} />
              <span><Icon size={21} />{roles[value]}</span></label>;
          })}
        </div></fieldset>}
        <div className="panel auth-fields">{registration && <Field label="نام و نام خانوادگی" name="full_name" required minLength={2} maxLength={120} autoComplete="name" />}
        {registration && <Field label="شماره تماس (اختیاری)" name="phone" type="tel" dir="ltr" maxLength={32} autoComplete="tel" />}
        {registration && role === "center_manager" && <Field label="کد ثبت‌نام مسئول مرکز"
          name="manager_registration_code" type="password" dir="ltr" required maxLength={256} autoComplete="off" />}
        <CredentialsFields newAccount={registration} /></div>
      </ActionForm>
      <p className="auth-alternate">{registration ? "قبلاً ثبت‌نام کرده‌اید؟" : "حساب کاربری ندارید؟"}{" "}
        <Link to={registration ? "/login" : "/register"}>{registration ? "ورود" : "ثبت‌نام"}</Link></p>
    </section>
  </main>;
}

export function AccountPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [logoutOpener, setLogoutOpener] = useState<HTMLButtonElement>();
  if (!user) return null;
  return <Screen title="حساب من">
    <section className="hero account-hero"><UserRound size={29} /><div><h2>{user.full_name}</h2><p>{roles[user.role]}</p></div></section>
    <dl className="panel details">
      <div><dt>نام کاربری</dt><dd><bdi>{user.username}</bdi></dd></div>
      <div><dt>شماره تماس</dt><dd><bdi>{user.phone || "ثبت نشده"}</bdi></dd></div>
    </dl>
    <button className="btn danger" onClick={(event) => setLogoutOpener(event.currentTarget)}><LogOut size={18} />خروج از حساب</button>
    {logoutOpener && <Modal title="خروج از حساب کاربری" close={() => setLogoutOpener(undefined)} opener={logoutOpener} centered>
      <p>از حساب خود خارج می‌شوید؟</p><div className="split">
        <button className="btn danger" onClick={() => { logout(); navigate("/login", { replace: true }); }}>خروج</button>
        <button className="btn secondary" onClick={() => setLogoutOpener(undefined)}>ماندن در حساب</button>
      </div>
    </Modal>}
  </Screen>;
}

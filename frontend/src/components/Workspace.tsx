import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  CalendarDays, ClipboardList, Heart, House, ListChecks, Search, UserRound, UsersRound, Bell, Check, X,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigationType } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Brand } from "./ui";
import { roles } from "../utils/locale";

const tabs = {
  family: [{ label: "خانه", icon: House, path: "" }, { label: "عزیزان من", icon: Heart, path: "/profiles" },
    { label: "وظایف", icon: ListChecks, path: "/tasks" }, { label: "خدمات", icon: Search, path: "/services" }],
  caregiver: [{ label: "خانه", icon: House, path: "" }, { label: "وظایف", icon: ListChecks, path: "/tasks" },
    { label: "درخواست‌ها", icon: Bell, path: "/requests" }, { label: "برنامه کاری", icon: CalendarDays, path: "/schedule" }],
  center_manager: [{ label: "خانه", icon: House, path: "" }, { label: "مراقبان", icon: UsersRound, path: "/caregivers" },
    { label: "درخواست‌ها", icon: ClipboardList, path: "/requests" }, { label: "تقویم کاری", icon: CalendarDays, path: "/schedules" }],
};

const Notify = createContext<((message: string, warning?: boolean) => void) | null>(null);
export function useNotify() {
  const notify = useContext(Notify);
  if (!notify) throw new Error("Workspace is required");
  return notify;
}

export function Workspace() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const navigationType = useNavigationType();
  const main = useRef<HTMLElement>(null);
  const [toast, setToast] = useState<{ message: string; warning: boolean }>();
  const notify = useCallback((message: string, warning = false) => setToast({ message, warning }), []);
  useEffect(() => {
    if (!toast) return;
    const timeout = window.setTimeout(() => setToast(undefined), toast.warning ? 9000 : 5000);
    return () => window.clearTimeout(timeout);
  }, [toast]);
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
    main.current?.querySelector("h1")?.focus({ preventScroll: true });
  }, [pathname]);
  if (!user) return null;
  const base = `/dashboard/${user.role}`;
  return <Notify.Provider value={notify}>
    <a className="skip" href="#content">رفتن به محتوای اصلی</a>
    <div className="workspace">
      <aside className="sidebar">
        <Link className="sidebar-brand" to={base} aria-label={`همراه مراقبت، خانهٔ پنل ${roles[user.role]}`}>
          <Brand small /><span>همراه مراقبت<small>{roles[user.role]}</small></span>
        </Link>
        <nav aria-label="ناوبری اصلی">
          {[...tabs[user.role], { label: "حساب من", icon: UserRound, path: "/account" }].map(({ path, label, icon: Icon }) =>
            <NavLink key={path} to={base + path} end={!path}>
              <span className="nav-icon"><Icon size={21} /></span><span>{label}</span>
            </NavLink>,
          )}
        </nav>
      </aside>
      <main id="content" className={`workspace-main ${navigationType === "POP" ? "route-back" : ""}`} ref={main} key={pathname} tabIndex={-1}>
        <Outlet />
      </main>
    </div>
    {toast && <div className={`toast ${toast.warning ? "warning" : "success"}`} role="status">
      <Check size={19} />{toast.message}<button className="icon-btn" onClick={() => setToast(undefined)} aria-label="بستن پیام"><X size={17} /></button>
    </div>}
  </Notify.Provider>;
}

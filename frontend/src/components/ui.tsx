import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import {
  AlertCircle, ArrowRight, Check, ChevronLeft, Clock3, HeartHandshake, Inbox, LoaderCircle, X,
} from "lucide-react";
import { Link } from "react-router-dom";
import { ApiError, apiRequest } from "../services/apiClient";
import { requestStatuses, taskStatuses } from "../utils/locale";
import type { RequestStatus, TaskStatus } from "../types/api";

export function useResource<T>(path: string | null) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ path: string; revision: number; data?: T; error?: Error }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    apiRequest<T>(path, { signal: controller.signal }).then(
      (data) => { if (!controller.signal.aborted) setResult({ path, revision, data }); },
      (error: Error) => { if (!controller.signal.aborted) setResult({ path, revision, error }); },
    );
    return () => controller.abort();
  }, [path, revision]);
  const current = result?.path === path && result.revision === revision ? result : undefined;
  return { data: current?.data, error: current?.error, loading: Boolean(path && !current), reload: () => setRevision((value) => value + 1) };
}

export function Screen({ title, hint, back, action, children }: {
  title: string; hint?: string; back?: string; action?: ReactNode; children: ReactNode;
}) {
  return (
    <>
      <header className="screen-head">
        {back && <Link className="icon-btn" to={back} aria-label="بازگشت"><ArrowRight size={20} /></Link>}
        <div><h1 tabIndex={-1}>{title}</h1>{hint && <p>{hint}</p>}</div>
        {action && <div className="head-action">{action}</div>}
      </header>
      {children}
    </>
  );
}

export function Section({ title, to, link = "مشاهدهٔ همه", children }: {
  title: string; to?: string; link?: string; children: ReactNode;
}) {
  return <section className="section"><header className="section-head"><h2>{title}</h2>
    {to && <Link className="text-link" to={to}>{link}<ChevronLeft size={15} /></Link>}</header>{children}</section>;
}

export function Empty({ title = "موردی پیدا نشد", children }: { title?: string; children?: ReactNode }) {
  return <div className="empty"><span className="tile"><Inbox size={24} /></span><h3>{title}</h3>{children}</div>;
}

export function ErrorState({ error, retry }: { error: Error; retry?: () => void }) {
  return <div className="feedback error" role="alert"><AlertCircle size={19} /><div>{error.message}</div>
    {retry && <button className="btn quiet" onClick={retry}>تلاش دوباره</button>}</div>;
}

export function Loading() {
  return <div role="status" className="skeletons"><span className="sr-only">در حال بارگذاری…</span><i /><i /><i /></div>;
}

export function DataState<T>({ resource, children }: { resource: ReturnType<typeof useResource<T>>; children: (data: T) => ReactNode }) {
  if (resource.error) return <ErrorState error={resource.error} retry={resource.reload} />;
  if (resource.data === undefined) return <Loading />;
  return children(resource.data);
}

export function Status({ value, service = false }: { value: TaskStatus | RequestStatus; service?: boolean }) {
  const positive = ["Completed", "Confirmed"].includes(value);
  const negative = ["Rejected", "Missed", "Cancelled"].includes(value);
  const warning = ["Needs Follow-up", "Submitted"].includes(value);
  const Icon = positive ? Check : negative ? X : value === "Needs Follow-up" ? AlertCircle : Clock3;
  const tone = positive ? "success" : negative ? "danger" : warning ? "warning" : "neutral";
  return <span className={`status ${tone}`}><Icon size={13} />{service ? requestStatuses[value as RequestStatus] : taskStatuses[value as TaskStatus]}</span>;
}

export function Field({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return <label className="field">{label}<input {...props} /></label>;
}

export function SelectField({ label, children, ...props }: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  return <label className="field">{label}<select {...props}>{children}</select></label>;
}

export function TextField({ name, label, value, maxLength }: { name: string; label: string; value?: string | null; maxLength?: number }) {
  return <label className="field">{label}<textarea name={name} defaultValue={value ?? ""} maxLength={maxLength} rows={3} /></label>;
}

export function DateField(props: Omit<Parameters<typeof Field>[0], "type">) {
  return <Field dir="ltr" placeholder="۱۴۰۵/۰۹/۱۲" inputMode="text" {...props} />;
}

export function TimeField(props: Omit<Parameters<typeof Field>[0], "type">) {
  return <Field dir="ltr" placeholder="۰۹:۰۰" inputMode="text" maxLength={5} {...props} />;
}

export const field = (form: FormData, key: string) => String(form.get(key) ?? "").trim();
export const optional = (form: FormData, key: string) => field(form, key) || null;

export function ActionForm({ action, submit, children, className = "form", tone = "primary" }: {
  action: (data: FormData) => Promise<void> | void; submit: string; children?: ReactNode; className?: string; tone?: string;
}) {
  const pendingRef = useRef(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<Error>();
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pendingRef.current) return;
    const form = event.currentTarget;
    const invalid = form.querySelector<HTMLElement>(":invalid");
    if (invalid) {
      const label = invalid.closest(".field")?.firstChild?.textContent?.trim();
      setError(new Error(label ? `مقدار «${label}» را بررسی کنید.` : "اطلاعات واردشده را بررسی کنید."));
      invalid.focus();
      return;
    }
    const data = new FormData(form);
    pendingRef.current = true;
    setPending(true);
    setError(undefined);
    try {
      await action(data);
    } catch (reason) {
      const failure = reason instanceof Error ? reason : new Error("انجام عملیات ممکن نشد.");
      setError(failure);
      if (failure instanceof ApiError && failure.field) {
        const input = form.elements.namedItem(failure.field);
        if (input instanceof HTMLElement) input.focus();
      }
    } finally {
      pendingRef.current = false;
      setPending(false);
    }
  }
  return <form className={className} noValidate onSubmit={handleSubmit} aria-busy={pending}>
    {children}
    {error && <ErrorState error={error} />}
    <button className={`btn ${tone}`} disabled={pending} type="submit">{pending && <LoaderCircle className="spin" size={18} />}{submit}</button>
  </form>;
}

export function Modal({ title, close, opener, centered = false, children }: {
  title: string; close: () => void; opener: HTMLElement; centered?: boolean; children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useId();
  const [closing, setClosing] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => {
      element?.close();
      if (opener.isConnected) opener.focus();
      window.clearTimeout(timer.current);
    };
  }, [opener]);
  function dismiss() {
    if (closing) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) close();
    else {
      setClosing(true);
      timer.current = window.setTimeout(close, 180);
    }
  }
  return <dialog ref={dialog} className={`${centered ? "centered" : "sheet"}${closing ? " closing" : ""}`} aria-labelledby={heading}
    onCancel={(event) => { event.preventDefault(); dismiss(); }}
    onClick={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
    <div className="dialog-content"><header><h2 id={heading}>{title}</h2><button className="icon-btn" onClick={dismiss} aria-label="بستن"><X size={20} /></button></header>{children}</div>
  </dialog>;
}

export function Brand({ small = false }: { small?: boolean }) {
  return <span className={small ? "brand-mini" : "brand-mark"} aria-hidden="true"><HeartHandshake size={small ? 23 : 61} strokeWidth={1.6} /></span>;
}

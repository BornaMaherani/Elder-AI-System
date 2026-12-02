import { useState } from "react";
import { CalendarDays, ClipboardList, Clock3, Plus, Search, UserRound } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ActionForm, DataState, DateField, Empty, ErrorState, Field, Loading, Modal, Screen, Section, SelectField, Status, TextField, TimeField,
  field, optional, useResource,
} from "../components/ui";
import { useNotify } from "../components/Workspace";
import { useAuth } from "../context/AuthContext";
import { query, write } from "../services/apiClient";
import type { CareRequest, Caregiver, Profile, RequestStatus, UserRole } from "../types/api";
import { ascii, number, requestStatuses, showDate, showTime, tehranDateTime } from "../utils/locale";

const familyBase = "/dashboard/family";
const services = `${familyBase}/services`;
const steps: RequestStatus[] = ["Submitted", "Confirmed", "In Progress", "Completed"];
export const openRequest = (request: CareRequest) => steps.slice(0, 3).includes(request.status);

export function BookingWindow({ starts_at, ends_at, scheduled_slot }: Pick<CareRequest, "starts_at" | "ends_at" | "scheduled_slot">) {
  if (!starts_at || !ends_at) return <>{scheduled_slot}</>;
  return <>{showDate(starts_at)} · {showTime(starts_at)} تا {showDate(starts_at) !== showDate(ends_at) && `${showDate(ends_at)}، `}{showTime(ends_at)}</>;
}

export function RequestCard({ request, to }: { request: CareRequest; to: string }) {
  return <Link className="record request-record" to={to}>
    <span className="tile peach"><ClipboardList size={20} /></span>
    <div className="record-body"><h3>درخواست {number(request.id)}{request.caregiver_name && ` · ${request.caregiver_name}`}</h3>
      <p>{request.recipient_name && `${request.recipient_name} · `}<BookingWindow {...request} /></p></div>
    <Status value={request.status} service />
  </Link>;
}

export function CaregiverCard({ profile, to, manager = false }: { profile: Caregiver; to: string; manager?: boolean }) {
  return <Link className="record caregiver-record" to={to}>
    <span className="tile"><UserRound size={22} /></span>
    <div className="record-body"><h3>{profile.full_name}</h3><p>{profile.approx_zone} · {number(profile.experience_years)} سال سابقه</p>
      <p>{profile.skill_list.join("، ")}</p></div>
    {manager && <span className={`status ${profile.is_active ? "success" : "neutral"}`}>{profile.is_active ? "فعال" : "غیرفعال"}</span>}
  </Link>;
}

function windowInput(form: FormData) {
  const values = ["start_date", "start_time", "end_date", "end_time"].map((key) => field(form, key));
  if (!values.some(Boolean)) return {};
  if (!values.every(Boolean)) throw new Error("تاریخ و ساعت شروع و پایان را کامل کنید.");
  const [startDate, startTime, endDate, endTime] = values;
  const start = tehranDateTime(startDate, startTime);
  const end = tehranDateTime(endDate, endTime);
  if (end <= start) throw new Error("پایان بازه باید پس از شروع باشد.");
  return { starts_at: start, ends_at: end };
}

function WindowFields({ params }: { params?: URLSearchParams }) {
  return <div className="grid date-pairs">
    <div className="split"><DateField label="تاریخ شمسی شروع" name="start_date" defaultValue={params?.get("start_date") ?? ""} />
      <TimeField label="ساعت شروع" name="start_time" defaultValue={params?.get("start_time") ?? ""} /></div>
    <div className="split"><DateField label="تاریخ شمسی پایان" name="end_date" defaultValue={params?.get("end_date") ?? ""} />
      <TimeField label="ساعت پایان" name="end_time" defaultValue={params?.get("end_time") ?? ""} /></div>
  </div>;
}

export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const filters = Object.fromEntries(params);
  const caregivers = useResource<Caregiver[]>(query("/caregivers", {
    q: filters.q, skill: filters.skill, approx_zone: filters.approx_zone, slot: filters.slot,
    min_experience: filters.min_experience, starts_at: filters.starts_at, ends_at: filters.ends_at,
  }));
  function filter(form: FormData) {
    const experience = ascii(field(form, "min_experience"));
    if (experience && (!/^\d+$/.test(experience) || Number(experience) > 60)) throw new Error("حداقل سابقه را بین صفر تا ۶۰ سال وارد کنید.");
    const next = new URLSearchParams();
    for (const [key, value] of form.entries()) if (typeof value === "string" && value.trim()) next.set(key, value.trim());
    if (experience) next.set("min_experience", experience);
    for (const [key, value] of Object.entries(windowInput(form))) next.set(key, value);
    setParams(next);
  }
  return <Screen title="یافتن مراقب" hint="جست‌وجو بر اساس محدوده، مهارت و زمان آزاد"
    action={<Link className="btn secondary" to={`${familyBase}/requests`}>درخواست‌های من</Link>}>
    <ActionForm key={params.toString()} className="panel form" submit="جست‌وجوی مراقب" action={filter}>
      <Field label="نام مراقب یا عبارت جست‌وجو" name="q" maxLength={120} defaultValue={filters.q} />
      <div className="grid filter-grid">
        <Field label="مهارت" name="skill" maxLength={100} defaultValue={filters.skill} />
        <Field label="محدودهٔ تقریبی" name="approx_zone" maxLength={100} defaultValue={filters.approx_zone} />
        <Field label="حداقل سابقه (سال)" name="min_experience" inputMode="numeric" maxLength={2} defaultValue={filters.min_experience} />
        <Field label="نام بازهٔ آزاد" name="slot" maxLength={100} defaultValue={filters.slot} />
      </div>
      <details className="filter-details" open={Boolean(filters.starts_at)}><summary><CalendarDays size={16} />بازهٔ دقیق تاریخ و ساعت</summary><WindowFields params={params} /></details>
      {params.size > 0 && <button className="btn quiet" type="button" onClick={() => setParams({})}>پاک کردن فیلترها</button>}
    </ActionForm>
    <Section title="مراقبان">
      <DataState resource={caregivers}>{(items) => items.length ? <div className="grid">
        {items.map((item) => <CaregiverCard key={item.user_id} profile={item} to={query(`${services}/${item.user_id}`, filters)} />)}
      </div> : <Empty title="مراقب منطبق با جست‌وجو پیدا نشد"><p>محدوده یا فیلترهای دیگر را تغییر دهید.</p></Empty>}</DataState>
    </Section>
  </Screen>;
}

export function PublicCaregiverPage() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const filters = Object.fromEntries(params);
  const profile = useResource<Caregiver>(`/caregivers/${id}`);
  return <Screen title={profile.data?.full_name ?? "پروفایل مراقب"} back={query(services, filters)}>
    <DataState resource={profile}>{(person) => <>
      <div className="hero identity"><span className="tile peach"><UserRound size={23} /></span><div><h2>{person.full_name}</h2>
        <p>{person.approx_zone} · {number(person.experience_years)} سال سابقه</p></div></div>
      <Section title="مهارت‌ها"><div className="chips">{person.skill_list.map((skill) => <span className="chip" key={skill}>{skill}</span>)}</div></Section>
      <Section title="زمان‌های آزاد">
        {person.free_slot_list.length ? <div className="chips">{person.free_slot_list.map((slot) => <span className="chip" key={slot}><Clock3 size={15} />{slot}</span>)}</div>
          : <Empty title="زمان آزاد اعلام نشده است" />}
      </Section>
      {person.is_active && person.free_slot_list.length > 0 && <Link className="btn primary" to={query(`${services}/${id}/request`, filters)}>ثبت درخواست خدمت</Link>}
    </>}</DataState>
  </Screen>;
}

export function RequestEditor() {
  const { id } = useParams();
  const navigate = useNavigate();
  const notify = useNotify();
  const [params] = useSearchParams();
  const caregiver = useResource<Caregiver>(`/caregivers/${id}`);
  const profiles = useResource<Profile[]>("/profiles");
  const person = caregiver.data;
  const matchesSlot = person?.free_slot_list.find((slot) => slot === params.get("slot"));
  const failure = caregiver.error ?? profiles.error;
  return <Screen title="ثبت درخواست خدمت" hint={person?.full_name} back={query(`${services}/${id}`, Object.fromEntries(params))}>
    {failure ? <ErrorState error={failure} retry={caregiver.error ? caregiver.reload : profiles.reload} /> :
      !person || !profiles.data ? <Loading /> :
      !person.is_active || !person.free_slot_list.length ? <Empty title="فعلاً زمان آزادی برای این مراقب وجود ندارد" /> :
      !profiles.data.length ? <Empty title="ابتدا پروندهٔ سالمند را ثبت کنید">
        <Link className="text-link" to={`${familyBase}/profiles/new`}>افزودن پرونده</Link></Empty> :
      <ActionForm className="panel form editor" submit="ارسال درخواست" action={async (data) => {
        const created = await write<CareRequest>("/care-requests", "POST", {
          recipient_id: Number(field(data, "recipient_id")), caregiver_user_id: person.user_id,
          scheduled_slot: field(data, "scheduled_slot"), notes: optional(data, "notes"), ...windowInput(data),
        });
        notify("درخواست خدمت ثبت شد و در انتظار پذیرش است.");
        navigate(`${familyBase}/requests/${created.id}`, { replace: true });
      }}>
        <SelectField label="پروندهٔ سالمند" name="recipient_id" required>
          {profiles.data.map((profile) => <option value={profile.id} key={profile.id}>{profile.full_name}</option>)}
        </SelectField>
        <SelectField label="بازهٔ آزاد مراقب" name="scheduled_slot" required defaultValue={matchesSlot ?? ""}>
          <option value="" disabled>یک بازه انتخاب کنید</option>
          {person.free_slot_list.map((slot) => <option key={slot}>{slot}</option>)}
        </SelectField>
        <details className="filter-details" open={Boolean(params.get("start_date"))}>
          <summary><CalendarDays size={16} />تاریخ و ساعت دقیق (اختیاری)</summary><WindowFields params={params} />
        </details>
        <TextField name="notes" label="توضیحات تکمیلی (اختیاری)" maxLength={2000} />
      </ActionForm>}
  </Screen>;
}

export function RequestsPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const current = params.get("status") ?? "";
  const resource = useResource<CareRequest[]>(query("/care-requests", { status: current }));
  const base = `/dashboard/${user?.role}/requests`;
  const family = user?.role === "family";
  return <Screen title={family ? "درخواست‌های من" : user?.role === "center_manager" ? "نظارت بر درخواست‌ها" : "درخواست‌های خدمت"}
    action={family && <Link className="btn primary" to={services}><Plus size={18} />درخواست جدید</Link>}>
    <div className="chips" aria-label="فیلتر وضعیت درخواست‌ها">
      {[["", "همه"], ...Object.entries(requestStatuses)].map(([key, label]) => <button type="button" className="chip" key={key}
        aria-pressed={key === current} onClick={() => setParams(key ? { status: key } : {})}>{label}</button>)}
    </div>
    <DataState resource={resource}>{(items) => items.length ? <div className="stack">
      {items.map((request) => <RequestCard request={request} key={request.id} to={`${base}/${request.id}`} />)}
    </div> : <Empty title="درخواستی در این وضعیت وجود ندارد">
      {family && <Link className="text-link" to={services}><Search size={16} />یافتن مراقب</Link>}</Empty>}</DataState>
  </Screen>;
}

const cancellable: Record<UserRole, RequestStatus[]> = {
  family: ["Submitted", "Confirmed"], caregiver: ["Confirmed", "In Progress"], center_manager: ["Submitted", "Confirmed", "In Progress"],
};

const actions = {
  accept: { label: "پذیرش درخواست", message: "درخواست پذیرفته شد و به برنامهٔ کاری اضافه شد." },
  reject: { label: "رد درخواست", message: "درخواست رد شد." },
  cancel: { label: "لغو درخواست", message: "درخواست لغو شد." },
  start: { label: "شروع خدمت", message: "شروع خدمت ثبت شد." },
  complete: { label: "پایان خدمت", message: "پایان خدمت ثبت شد." },
};
type Action = keyof typeof actions;

export function RequestPage() {
  const { user } = useAuth();
  const { id } = useParams();
  const notify = useNotify();
  const [dialog, setDialog] = useState<{ action: Action; opener: HTMLButtonElement }>();
  const endpoint = `/care-requests/${id}`;
  const resource = useResource<CareRequest>(endpoint);
  const role = user?.role ?? "family";
  async function submit(data: FormData) {
    const action = dialog?.action;
    if (!action) return;
    if (action === "start" || action === "complete") {
      await write(`${endpoint}/status`, "PATCH", { status: action === "start" ? "In Progress" : "Completed" });
    } else {
      await write(`${endpoint}/${action}`, "PUT", action === "accept" ? undefined : { reason: optional(data, "reason") });
    }
    notify(actions[action].message);
    setDialog(undefined);
    resource.reload();
  }
  return <Screen title={resource.data ? `درخواست خدمت ${number(resource.data.id)}` : "جزئیات درخواست"} back={`/dashboard/${role}/requests`}>
    <DataState resource={resource}>{(request) => {
      const current = steps.indexOf(request.status);
      const caregiverAction = role === "caregiver"
        ? ({ Submitted: "accept", Confirmed: "start", "In Progress": "complete" } as Partial<Record<RequestStatus, Action>>)[request.status]
        : undefined;
      return <>
        <div className="hero"><CalendarDays size={23} /><h2>{request.recipient_name ?? "پروندهٔ سالمند"}</h2>
          <p><BookingWindow {...request} /></p></div>
        <div className="grid dashboard-grid">
          <Section title="جزئیات خدمت"><dl className="panel details">
            <div><dt>وضعیت فعلی</dt><dd><Status value={request.status} service /></dd></div>
            <div><dt>مراقب</dt><dd>{request.caregiver_name || "ثبت نشده"}</dd></div>
            <div><dt>محدوده</dt><dd>{request.caregiver_approx_zone || "ثبت نشده"}</dd></div>
            {request.notes && <div><dt>توضیحات</dt><dd>{request.notes}</dd></div>}
            {request.status_reason && <div><dt>دلیل ثبت شده</dt><dd>{request.status_reason}</dd></div>}
            <div><dt>آخرین تغییر</dt><dd>{showDate(request.updated_at)} · {showTime(request.updated_at)}</dd></div>
          </dl></Section>
          <Section title="پیگیری درخواست">
            {current < 0 ? <p className="panel"><Status value={request.status} service /></p> :
              <ol className="timeline panel">{steps.map((step, index) => <li key={step} data-done={index <= current} aria-current={index === current ? "step" : undefined}>
                <span>{number(index + 1)}</span>{requestStatuses[step]}</li>)}</ol>}
            <div className="actions">
              {caregiverAction && <button className="btn primary" onClick={(event) => setDialog({ action: caregiverAction, opener: event.currentTarget })}>{actions[caregiverAction].label}</button>}
              {role === "caregiver" && request.status === "Submitted" && <button className="btn danger" onClick={(event) => setDialog({ action: "reject", opener: event.currentTarget })}>رد درخواست</button>}
              {cancellable[role].includes(request.status) && <button className="btn danger" onClick={(event) => setDialog({ action: "cancel", opener: event.currentTarget })}>لغو درخواست</button>}
            </div>
          </Section>
        </div>
      </>;
    }}</DataState>
    {dialog && <Modal title={actions[dialog.action].label} close={() => setDialog(undefined)} opener={dialog.opener}>
      <ActionForm action={submit} submit="تأیید" tone={dialog.action === "reject" || dialog.action === "cancel" ? "danger" : "primary"}>
        <p>آیا «{actions[dialog.action].label}» را تأیید می‌کنید؟</p>
        {(dialog.action === "reject" || dialog.action === "cancel") && <TextField name="reason" label="دلیل (اختیاری)" maxLength={1000} />}
      </ActionForm>
    </Modal>}
  </Screen>;
}

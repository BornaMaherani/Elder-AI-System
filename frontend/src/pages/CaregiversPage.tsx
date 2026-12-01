import { CalendarDays, Clock3, Plus, UserRound } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ActionForm, DataState, Empty, ErrorState, Field, Screen, Section, SelectField, Status, field, useResource,
} from "../components/ui";
import { useNotify } from "../components/Workspace";
import { query, write } from "../services/apiClient";
import type { ManagedCaregiver, Schedule } from "../types/api";
import { ascii, localPhone, number } from "../utils/locale";
import { CredentialsFields } from "./LoginPage";
import { BookingWindow, CaregiverCard } from "./RequestsPage";

const manager = "/dashboard/center_manager";
const caregiver = "/dashboard/caregiver";
const directory = `${manager}/caregivers`;

export function DirectoryPage({ schedule = false }: { schedule?: boolean }) {
  const [params, setParams] = useSearchParams();
  const endpoint = query("/center/caregivers", {
    q: params.get("q") || undefined, skill: params.get("skill") || undefined, approx_zone: params.get("approx_zone") || undefined,
    is_active: params.get("is_active") || undefined,
  });
  const resource = useResource<ManagedCaregiver[]>(endpoint);
  return <Screen title={schedule ? "تقویم کاری مراقبان" : "مدیریت مراقبان"}
    hint={schedule ? "یک مراقب را برای مشاهدهٔ برنامه کاری انتخاب کنید." : "فهرست مراقبان، مهارت‌ها و زمان‌های کاری"}
    action={!schedule && <Link className="btn primary" to={`${directory}/new`}><Plus size={18} />ثبت مراقب جدید</Link>}>
    <ActionForm key={params.toString()} className="panel form" submit="جست‌وجو" tone="secondary" action={(data) => {
      const updated = new URLSearchParams();
      for (const key of ["q", "skill", "approx_zone", "is_active"]) {
        const value = field(data, key);
        if (value) updated.set(key, value);
      }
      setParams(updated);
    }}>
      <div className="grid filter-grid">
        <Field name="q" label="نام یا نام کاربری مراقب" defaultValue={params.get("q") ?? ""} maxLength={120} />
        <Field name="skill" label="مهارت" defaultValue={params.get("skill") ?? ""} maxLength={100} />
        <Field name="approx_zone" label="محدودهٔ تقریبی" defaultValue={params.get("approx_zone") ?? ""} maxLength={100} />
        <SelectField name="is_active" label="وضعیت فعالیت" defaultValue={params.get("is_active") ?? ""}>
          <option value="">همه</option><option value="true">فعال</option><option value="false">غیرفعال</option>
        </SelectField>
      </div>
      {params.size > 0 && <button className="btn quiet" type="button" onClick={() => setParams({})}>پاک کردن فیلترها</button>}
    </ActionForm>
    <DataState resource={resource}>{(items) => items.length ? <div className="grid">
      {items.map((item) => <CaregiverCard key={item.user_id} manager profile={item} to={schedule ? `${manager}/schedules/${item.user_id}` : `${directory}/${item.user_id}`} />)}
    </div> : <Empty title="مراقبی در این فهرست نیست" />}</DataState>
  </Screen>;
}

function PersonDetails({ profile, showPhone }: { profile: ManagedCaregiver; showPhone?: boolean }) {
  return <dl className="panel details">
    <div><dt>نام کاربری</dt><dd><bdi>{profile.username}</bdi></dd></div>
    {showPhone && <div><dt>شماره تماس</dt><dd><bdi>{profile.phone || "ثبت نشده"}</bdi></dd></div>}
    <div><dt>محدودهٔ تقریبی</dt><dd>{profile.approx_zone}</dd></div>
    <div><dt>سابقه</dt><dd>{number(profile.experience_years)} سال</dd></div>
    <div><dt>مهارت‌ها</dt><dd>{profile.skill_list.join("، ")}</dd></div>
    <div><dt>وضعیت فعالیت</dt><dd>{profile.is_active ? "فعال" : "غیرفعال"}</dd></div>
  </dl>;
}

export function ManagerCaregiverPage() {
  const { id } = useParams();
  const resource = useResource<ManagedCaregiver>(`/center/caregivers/${id}`);
  const page = `${directory}/${id}`;
  return <Screen title={resource.data?.full_name ?? "پروندهٔ مراقب"} back={directory}>
    <DataState resource={resource}>{(profile) => <>
      <div className="hero identity"><span className="tile peach"><UserRound size={23} /></span><div><h2>{profile.full_name}</h2><p>{profile.approx_zone}</p></div>
        <Link className="btn inverse" to={`${page}/edit`}>ویرایش مراقب</Link></div>
      <PersonDetails profile={profile} showPhone />
      <div className="split"><Link className="btn secondary" to={`${page}/availability`}>ویرایش زمان‌های آزاد</Link>
        <Link className="btn peach" to={`${manager}/schedules/${id}`}><CalendarDays size={18} />مشاهدهٔ برنامهٔ کاری</Link></div>
    </>}</DataState>
  </Screen>;
}

function listInput(raw: string, label: string, min: number) {
  const items = raw.split(/[,،\n]/).map((value) => value.trim()).filter(Boolean);
  if (!items.length || items.some((item) => item.length < min)) throw new Error(`برای «${label}» مورد معتبر وارد کنید.`);
  return items;
}

export function ManagerCaregiverEditor() {
  const { id } = useParams();
  const navigate = useNavigate();
  const notify = useNotify();
  const endpoint = id ? `/center/caregivers/${id}` : "/center/caregivers/register";
  const resource = useResource<ManagedCaregiver>(id ? endpoint : null);
  const editor = (profile?: ManagedCaregiver) => <ActionForm submit={profile ? "ذخیرهٔ تغییرات" : "ثبت مراقب"} className="panel form editor" action={async (data) => {
    const experience = ascii(field(data, "experience_years"));
    if (!/^\d+$/.test(experience) || Number(experience) > 60) throw new Error("سابقه را بین صفر تا ۶۰ سال وارد کنید.");
    const phone = localPhone(field(data, "phone"));
    if (phone && !/^\+?[0-9]{8,15}$/.test(phone)) throw new Error("شماره تماس معتبر را وارد کنید.");
    const details = {
      full_name: field(data, "full_name"), phone: phone || null, approx_zone: field(data, "approx_zone"),
      experience_years: Number(experience), skills: listInput(field(data, "skills"), "مهارت‌ها", 2),
      is_active: data.get("is_active") === "on",
    };
    const password = String(data.get("password") ?? "");
    if (!profile && new TextEncoder().encode(password).length > 72) throw new Error("رمز عبور را کوتاه‌تر کنید.");
    const saved = profile ? await write<ManagedCaregiver>(endpoint, "PATCH", details)
      : await write<ManagedCaregiver>(endpoint, "POST", {
        ...details, username: field(data, "username"), password,
        available_slots: listInput(field(data, "available_slots"), "زمان‌های آزاد", 3),
      });
    notify(profile ? "تغییرات مراقب ذخیره شد." : "حساب و پروندهٔ مراقب ثبت شد.");
    navigate(`${directory}/${saved.user_id}`, { replace: true });
  }}>
    <Field name="full_name" label="نام و نام خانوادگی مراقب" required minLength={2} maxLength={120} defaultValue={profile?.full_name} />
    {!profile && <CredentialsFields newAccount />}
    <Field name="phone" label="شماره تماس (اختیاری)" type="tel" dir="ltr" maxLength={32} defaultValue={profile?.phone ?? ""} />
    <Field name="approx_zone" label="محدودهٔ تقریبی" required minLength={2} maxLength={100} defaultValue={profile?.approx_zone} />
    <Field name="experience_years" label="سال‌های سابقه" required inputMode="numeric" maxLength={2} defaultValue={profile?.experience_years ?? 0} />
    <Field name="skills" label="مهارت‌ها (جداشده با ویرگول)" required defaultValue={profile?.skill_list.join("، ")} />
    {!profile && <Field name="available_slots" label="زمان‌های آزاد (جداشده با ویرگول)" required />}
    <label className="checkbox"><input type="checkbox" name="is_active" defaultChecked={profile?.is_active ?? true} />مراقب فعال است</label>
  </ActionForm>;
  return <Screen title={id ? "ویرایش پروندهٔ مراقب" : "ثبت مراقب جدید"} back={id ? `${directory}/${id}` : directory}>
    {id ? <DataState resource={resource}>{editor}</DataState> : editor()}
  </Screen>;
}

function SlotList({ slots, label }: { slots: string[]; label: string }) {
  return <Section title={label}>{slots.length ? <div className="chips">{slots.map((slot) => <span className="chip" key={slot}><Clock3 size={15} />{slot}</span>)}</div>
    : <p className="panel muted">بازه‌ای ثبت نشده است.</p>}</Section>;
}

export function AvailabilityPage({ self = false }: { self?: boolean }) {
  const { id } = useParams();
  const endpoint = self ? "/caregivers/me" : `/center/caregivers/${id}`;
  const resource = useResource<ManagedCaregiver>(endpoint);
  const notify = useNotify();
  return <Screen title={self ? "پروفایل و زمان‌های آزاد" : "زمان‌های آزاد مراقب"} back={self ? `${caregiver}/schedule` : `${directory}/${id}`}>
    {self && resource.error && "status" in resource.error && resource.error.status === 404
      ? <Empty title="هنوز پروفایل مراقبت ثبت نشده است"><p>برای ثبت مهارت‌ها و زمان‌بندی با مسئول مرکز هماهنگ کنید.</p></Empty>
      : <DataState resource={resource}>{(profile) => <>
        <Section title={profile.full_name}><PersonDetails profile={profile} showPhone={!self} /></Section>
        <SlotList slots={profile.booked_slot_list} label="زمان‌های رزروشده" />
        <ActionForm submit="ذخیرهٔ زمان‌های آزاد" className="panel form editor" action={async (data) => {
          const slots = listInput(field(data, "available_slots"), "زمان‌های آزاد", 3);
          // Keep the advertised slot label where an existing request still holds a booking.
          const available = [...new Set([...slots, ...profile.available_slot_list.filter((slot) => profile.booked_slot_list.includes(slot))])];
          await write(`${endpoint}/availability`, "PUT", { available_slots: available, ...(self ? {} : { is_active: data.get("is_active") === "on" }) });
          notify("زمان‌های آزاد ذخیره شد.");
          resource.reload();
        }}>
          <Field name="available_slots" label="زمان‌های کاری (جداشده با ویرگول)" defaultValue={profile.available_slot_list.join("، ")} required />
          {!self && <label className="checkbox"><input type="checkbox" name="is_active" defaultChecked={profile.is_active} />مراقب فعال است</label>}
        </ActionForm>
      </>}</DataState>}
  </Screen>;
}

export function SchedulePage({ self = false }: { self?: boolean }) {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const path = self ? "/caregivers/me/schedule" : `/center/caregivers/${id}/schedule`;
  const resource = useResource<Schedule>(query(path, { include_completed: params.get("history") !== "no" }));
  return <Screen title={self ? "برنامهٔ کاری" : "تقویم کاری مراقب"} hint={resource.data?.caregiver_name} back={self ? undefined : `${manager}/schedules`}
    action={<Link className="btn secondary" to={self ? `${caregiver}/availability` : `${directory}/${id}/availability`}>زمان‌های آزاد</Link>}>
    {self && resource.error && "status" in resource.error && resource.error.status === 404
      ? <Empty title="برای نمایش برنامهٔ کاری باید پروفایل مراقبت ثبت شود." />
      : resource.error ? <ErrorState error={resource.error} retry={resource.reload} /> :
      <DataState resource={resource}>{(schedule) => <>
        <div className="grid dashboard-grid"><SlotList slots={schedule.free_slots} label="بازه‌های آزاد" />
          <SlotList slots={schedule.booked_slots} label="بازه‌های رزروشده" /></div>
        <Section title="خدمات در تقویم کاری">
          <label className="checkbox"><input type="checkbox" checked={params.get("history") !== "no"}
            onChange={(event) => setParams(event.target.checked ? {} : { history: "no" })} />نمایش خدمات پایان یافته</label>
          {schedule.scheduled_requests.length ? <div className="stack">
            {schedule.scheduled_requests.map((request) => <Link className="record" key={request.request_id}
              to={`${self ? caregiver : manager}/requests/${request.request_id}`}>
              <span className="tile"><CalendarDays size={20} /></span><div className="record-body">
                <h3>{request.recipient_name}</h3><p><BookingWindow {...request} /></p></div><Status value={request.status} service />
            </Link>)}
          </div> : <Empty title="خدمتی در برنامه کاری ثبت نشده است" />}
        </Section>
      </>}</DataState>}
  </Screen>;
}

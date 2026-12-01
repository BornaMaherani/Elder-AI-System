import { useEffect, useState } from "react";
import { CalendarDays, ClipboardList, Footprints, Pill, Plus, Utensils, UsersRound } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ActionForm, DataState, DateField, Empty, ErrorState, Field, Loading, Screen, Section, SelectField, Status, TextField, TimeField, field, optional, useResource,
} from "../components/ui";
import { useNotify } from "../components/Workspace";
import { useAuth } from "../context/AuthContext";
import { query, write } from "../services/apiClient";
import type { CareProfile, CareRequest, Profile, Task, TaskSummary, TaskType } from "../types/api";
import { isoDate, nowJalali, number, showDate, showTime, taskStatuses, taskTypes, tehranDateTime, tehranFields, today } from "../utils/locale";
import { ProfileDetails } from "./ProfilesPage";

const taskIcons = { medication: Pill, meal: Utensils, walk: Footprints, visit: UsersRound, routine: ClipboardList };
export const activeAssignment = (request: CareRequest) => request.status === "Confirmed" || request.status === "In Progress";

export function TaskCard({ task, to, recipient }: { task: Task; to: string; recipient?: string }) {
  const Icon = taskIcons[task.task_type] ?? ClipboardList;
  return <Link className="record task-record" to={to}>
    <span className={`tile ${task.task_type === "meal" ? "peach" : ""}`}><Icon size={20} /></span>
    <div className="record-body"><h3>{task.title}</h3><p>{recipient ? `${recipient} · ` : ""}{taskTypes[task.task_type]}{task.priority === "Important" ? " · اولویت مهم" : ""}</p></div>
    <div className="record-meta"><Status value={task.status} /><time dateTime={task.due_time}>{showTime(task.due_time)}</time></div>
  </Link>;
}

export function TaskCounts({ summary }: { summary: Pick<TaskSummary, "completed" | "not_completed" | "needs_follow_up"> }) {
  return <div className="metrics task-counts">
    <div className="metric success"><strong>{number(summary.completed)}</strong><span>انجام شده</span></div>
    <div className="metric neutral"><strong>{number(summary.not_completed)}</strong><span>انجام نشده</span></div>
    <div className="metric warning"><strong>{number(summary.needs_follow_up)}</strong><span>نیازمند پیگیری</span></div>
  </div>;
}

export function TasksPage() {
  const { user } = useAuth();
  const family = user?.role === "family";
  const base = `/dashboard/${user?.role}/tasks`;
  const [params, setParams] = useSearchParams();
  const profiles = useResource<Profile[]>(family ? "/profiles" : null);
  const preferred = params.get("profile");
  const profile = profiles.data?.find((item) => String(item.id) === preferred) ?? profiles.data?.[0];
  const [date, setDate] = useState(today);
  const [status, setStatus] = useState("");
  const endpoint = family ? profile && `/profiles/${profile.id}/tasks/summary` : "/tasks/assigned";
  const resource = useResource<Task[] | TaskSummary>(endpoint ? query(endpoint, { date }) : null);
  const items = resource.data ? (Array.isArray(resource.data) ? resource.data : resource.data.items) : [];
  const visible = status ? items.filter((task) => task.status === status) : items;
  return <Screen title={family ? "وظایف روزانه" : "وظایف محول‌شده"} hint="برنامه و وضعیت انجام وظایف مراقبت"
    action={<Link className="btn primary" to={`${base}/new${profile ? `?profile=${profile.id}` : ""}`}><Plus size={18} />{family ? "افزودن وظیفه" : "یادآوری دارو"}</Link>}>
    {family && <DataState resource={profiles}>{(available) => available.length
      ? <SelectField label="پروندهٔ سالمند" value={profile?.id ?? ""} onChange={(event) => setParams({ profile: event.target.value })}>
        {available.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}</SelectField>
      : <Empty title="برای ثبت وظیفه، ابتدا یک پرونده بسازید"><Link className="text-link" to="/dashboard/family/profiles/new">افزودن پرونده</Link></Empty>}</DataState>}
    {endpoint && <>
      <ActionForm className="filters task-date" submit="نمایش وظایف" tone="secondary" action={(data) => {
        const input = field(data, "date");
        setDate(input ? isoDate(input) : "");
      }}><DateField label="تاریخ شمسی (خالی برای همهٔ روزها)" name="date" defaultValue={nowJalali()} /></ActionForm>
      <DataState resource={resource}>{(data) => <>
        {!Array.isArray(data) && <TaskCounts summary={data} />}
        <div className="chips" aria-label="فیلتر وضعیت وظایف">
          {[["", "همه"], ...Object.entries(taskStatuses)].map(([value, label]) =>
            <button type="button" className="chip" aria-pressed={status === value} onClick={() => setStatus(value)} key={value}>{label}</button>)}
        </div>
        {visible.length ? <div className="stack">{visible.map((task) => <TaskCard task={task} key={task.id} to={`${base}/${task.id}`} recipient={profile?.full_name} />)}</div>
          : <Empty title="وظیفه‌ای برای این فیلترها وجود ندارد" />}
      </>}</DataState>
    </>}
  </Screen>;
}

function CaregiverRecipient({ id }: { id: number }) {
  const resource = useResource<CareProfile>(`/profiles/${id}/care`);
  if (resource.error) return null;
  return <Section title={resource.data?.full_name ?? "پروندهٔ مراقبت"}>
    <DataState resource={resource}>{(data) => <ProfileDetails profile={data} />}</DataState>
  </Section>;
}

export function TaskPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const family = user?.role === "family";
  const base = `/dashboard/${user?.role}/tasks`;
  const resource = useResource<Task>(`/tasks/${id}`);
  const [now, setNow] = useState(Date.now);
  const dueTime = resource.data ? Date.parse(resource.data.due_time) : undefined;
  useEffect(() => {
    if (dueTime === undefined || dueTime <= now) return;
    const timer = window.setTimeout(() => setNow(Date.now()), Math.min(60_000, Math.max(0, dueTime - Date.now())));
    return () => window.clearTimeout(timer);
  }, [dueTime, now]);
  const requests = useResource<CareRequest[]>(!family && resource.data?.task_type === "medication"
    ? query("/care-requests", { recipient_id: resource.data.recipient_id }) : null);
  const notify = useNotify();
  return <Screen title={resource.data?.title ?? "جزئیات وظیفه"} back={base}>
    <DataState resource={resource}>{(task) => {
      const editable = family || (task.task_type === "medication" && requests.data?.some(activeAssignment));
      const due = dueTime !== undefined && dueTime <= now;
      return <>
        <div className="hero"><CalendarDays size={23} /><h2>{taskTypes[task.task_type]}</h2><p>{showDate(task.due_time)} · {showTime(task.due_time)}</p></div>
        <div className="grid dashboard-grid">
          <Section title="جزئیات وظیفه">
            <dl className="panel details">
              <div><dt>وضعیت</dt><dd><Status value={task.status} /></dd></div>
              <div><dt>اولویت</dt><dd>{task.priority === "Important" ? "مهم" : "عادی"}</dd></div>
              {task.medication_name && <div><dt>نام دارو</dt><dd>{task.medication_name}</dd></div>}
              {task.instructions && <div><dt>توضیحات</dt><dd>{task.instructions}</dd></div>}
              {task.last_updated_at && <div><dt>آخرین ثبت وضعیت</dt><dd>{showDate(task.last_updated_at)} · {showTime(task.last_updated_at)}</dd></div>}
            </dl>
            {task.task_type === "medication" && <MedicationNote />}
            {editable && <Link className="btn secondary" to={`${base}/${id}/edit`}>ویرایش وظیفه</Link>}
          </Section>
          <div className="stack">
            <Section title="ثبت وضعیت انجام">
              {due ? <ActionForm className="panel form" submit="ثبت وضعیت" action={async (data) => {
                await write(`/tasks/${id}/status`, "PATCH", { status: field(data, "status") });
                notify("وضعیت وظیفه ذخیره شد.");
                resource.reload();
              }}><SelectField name="status" label="وضعیت انجام وظیفه" defaultValue={task.status}>
                {Object.entries(taskStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </SelectField></ActionForm> : <p className="feedback neutral">از ساعت مقرر می‌توانید وضعیت انجام را ثبت کنید.</p>}
            </Section>
            {!family && <CaregiverRecipient id={task.recipient_id} />}
          </div>
        </div>
      </>;
    }}</DataState>
  </Screen>;
}

function MedicationNote() {
  return <p className="feedback warning"><Pill size={18} />این یادآوری فقط برای هماهنگی مراقبت است و توصیه یا دستور پزشکی محسوب نمی‌شود.</p>;
}

export function TaskEditor() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { user } = useAuth();
  const family = user?.role === "family";
  const base = `/dashboard/${user?.role}/tasks`;
  const task = useResource<Task>(id ? `/tasks/${id}` : null);
  const profiles = useResource<Profile[]>(family ? "/profiles" : null);
  const requests = useResource<CareRequest[]>("/care-requests");
  const errorSource = task.error ? task : profiles.error ? profiles : requests.error ? requests : null;
  return <Screen title={id ? "ویرایش وظیفه" : family ? "افزودن وظیفه" : "افزودن یادآوری دارو"} back={id ? `${base}/${id}` : base}>
    {errorSource?.error ? <ErrorState error={errorSource.error} retry={errorSource.reload} />
      : !requests.data || (id && !task.data) || (family && !profiles.data) ? <Loading />
      : <TaskFields task={task.data} initialProfile={params.get("profile")} family={family}
          available={profiles.data ?? []} requests={requests.data} base={base} />}
  </Screen>;
}

function TaskFields({ task, initialProfile, family, available, requests, base }: {
  task?: Task; initialProfile: string | null; family: boolean; available: Profile[]; requests: CareRequest[]; base: string;
}) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const notify = useNotify();
  const active = requests.filter(activeAssignment);
  const recipients = family ? available.map(({ id, full_name }) => [id, full_name] as const)
    : [...new Map(active.map((request) => [request.recipient_id, request.recipient_name ?? "پروندهٔ سالمند"])).entries()];
  const [recipient, setRecipient] = useState(task?.recipient_id ??
    (recipients.find(([id]) => String(id) === initialProfile)?.[0] ?? recipients[0]?.[0] ?? 0));
  const [type, setType] = useState<TaskType>(family ? task?.task_type ?? "routine" : "medication");
  const current = task ? tehranFields(task.due_time) : { date: nowJalali(), time: "" };
  const assignees = [...new Map(active.filter((request) => request.recipient_id === recipient)
    .map((request) => [request.caregiver_user_id, request.caregiver_name ?? "مراقب"])).entries()];
  const previous = task?.assigned_caregiver_id ?? user?.id;
  const previousUnavailable = task && previous !== user?.id && !assignees.some(([id]) => id === previous);
  if (!task && !recipients.length) return <Empty title={family ? "ابتدا یک پروندهٔ سالمند بسازید" : "پرونده‌ای با تخصیص فعال ندارید"}>
    <Link className="text-link" to={family ? "/dashboard/family/profiles/new" : "/dashboard/caregiver/requests"}>{family ? "افزودن پرونده" : "مشاهدهٔ درخواست‌ها"}</Link>
  </Empty>;
  if (!family && task && (task.task_type !== "medication" || !recipients.some(([id]) => id === task.recipient_id))) {
    return <Empty title="ویرایش این وظیفه در دسترس نیست" />;
  }
  return <ActionForm className="panel form editor" submit={task ? "ذخیرهٔ وظیفه" : "ثبت وظیفه"} action={async (data) => {
    const assignee = family ? Number(field(data, "assigned_caregiver_id")) : user?.id;
    const details = {
      title: field(data, "title"), task_type: type, priority: field(data, "priority"),
      due_time: tehranDateTime(field(data, "date"), field(data, "time")), instructions: optional(data, "instructions"),
      medication_name: type === "medication" ? field(data, "medication_name") : null,
    };
    const saved = task
      ? await write<Task>(`/tasks/${task.id}`, "PATCH", { ...details, ...(assignee !== previous ? { assigned_caregiver_id: assignee } : {}) })
      : await write<Task>("/tasks", "POST", { ...details, assigned_caregiver_id: assignee, recipient_id: recipient });
    notify(saved.scheduling_warning?.message ?? (task ? "تغییرات وظیفه ذخیره شد." : "وظیفه ثبت شد."), Boolean(saved.scheduling_warning));
    navigate(`${base}/${saved.id}`, { replace: true });
  }}>
    {!task && <SelectField label="پروندهٔ سالمند" name="recipient_id" required value={recipient} onChange={(event) => setRecipient(Number(event.target.value))}>
      {recipients.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</SelectField>}
    <Field name="title" label="عنوان وظیفه" defaultValue={task?.title} required minLength={2} maxLength={160} />
    {family && <SelectField label="نوع وظیفه" name="task_type" value={type} onChange={(event) => setType(event.target.value as TaskType)}>
      {Object.entries(taskTypes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</SelectField>}
    {type === "medication" && <><MedicationNote /><Field label="نام دارو" name="medication_name" defaultValue={task?.medication_name ?? ""} required maxLength={160} /></>}
    {family && <SelectField key={recipient} label="فرد مسئول" name="assigned_caregiver_id" defaultValue={previous}>
      <option value={user?.id}>خودم · {user?.full_name}</option>
      {previousUnavailable && <option value={previous}>مراقب قبلی (بدون تغییر)</option>}
      {assignees.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
    </SelectField>}
    <div className="split"><DateField label="تاریخ شمسی" name="date" defaultValue={current.date} required />
      <TimeField label="ساعت تهران" name="time" defaultValue={current.time} required /></div>
    <SelectField label="اولویت" name="priority" defaultValue={task?.priority ?? "Normal"}>
      <option value="Normal">عادی</option><option value="Important">مهم</option>
    </SelectField>
    <TextField name="instructions" label="توضیحات (اختیاری)" value={task?.instructions} />
  </ActionForm>;
}

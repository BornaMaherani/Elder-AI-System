import { useState } from "react";
import { CalendarDays, ChevronLeft, Heart, Plus, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { DataState, Empty, Screen, Section, useResource } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { query } from "../services/apiClient";
import type { CareRequest, ManagedCaregiver, Profile, Schedule, Task, TaskSummary } from "../types/api";
import { number, showDate, today } from "../utils/locale";
import { BookingWindow, RequestCard, openRequest } from "./RequestsPage";
import { TaskCard } from "./TasksPage";

const family = "/dashboard/family";
const caregiver = "/dashboard/caregiver";
const manager = "/dashboard/center_manager";

export function FamilyDashboard() {
  const { user } = useAuth();
  const [day] = useState(today);
  const [now] = useState(Date.now);
  const [selected, setSelected] = useState<number>();
  const profiles = useResource<Profile[]>("/profiles");
  const requests = useResource<CareRequest[]>("/care-requests");
  const person = profiles.data?.find((profile) => profile.id === selected) ?? profiles.data?.[0];
  const summaries = useResource<TaskSummary>(person ? query(`/profiles/${person.id}/tasks/summary`, { date: day }) : null);
  const tasksLink = query(`${family}/tasks`, { profile: person?.id });
  return <Screen title={`سلام ${user?.full_name ?? ""} عزیز`} hint={`${showDate(day)} · وضعیت مراقبت امروز`}>
    <div className="dashboard-grid grid">
      <div className="stack">
        <DataState resource={profiles}>{(items) => person ? <>
          {items.length > 1 && <div className="chips" aria-label="انتخاب پروندهٔ مراقبت">
            {items.map((profile) => <button key={profile.id} type="button" className="chip" aria-pressed={person.id === profile.id}
              onClick={() => setSelected(profile.id)}>{profile.full_name}</button>)}
          </div>}
          <div className="hero spotlight">
          <div className="spotlight-top"><span className="tile peach"><Heart size={21} /></span>
            <div><h2>{person.full_name}</h2><p>{number(person.age)} ساله</p></div>
            {summaries.data && <span className="status peach">{number(summaries.data.completed)} از {number(summaries.data.total)} انجام شد</span>}
          </div>
          {summaries.data && summaries.data.total > 0 && <progress className="progress" value={summaries.data.completed} max={summaries.data.total} aria-label="پیشرفت وظایف امروز" />}
          <div className="spotlight-foot">
            {summaries.data ? <span>{number(summaries.data.needs_follow_up)} مورد نیازمند پیگیری</span> : <span>پروندهٔ مراقبت</span>}
            <Link to={`${family}/profiles/${person.id}`}>مشاهدهٔ پرونده<ChevronLeft size={15} /></Link>
          </div>
        </div></> : <div className="hero"><Heart size={24} /><h2>برای عزیزتان پروندهٔ مراقبت بسازید</h2>
          <p>وظایف روزانه و درخواست‌های خدمت را از یک جا پیگیری کنید.</p>
          <Link className="btn inverse" to={`${family}/profiles/new`}>افزودن پرونده</Link>
        </div>}</DataState>
        <div className="split quick-actions"><Link className="btn secondary" to={query(`${family}/tasks/new`, { profile: person?.id })}><Plus size={19} />افزودن وظیفه</Link>
          <Link className="btn peach" to={`${family}/services`}><Search size={19} />یافتن مراقب</Link></div>
      </div>
      <Section title="برنامهٔ مراقبت امروز" to={tasksLink} link="همهٔ وظایف">
        {person ? <DataState resource={summaries}>{(summary) => summary.items.length ? <div className="stack">
          {summary.items.slice(0, 4).map((task) => <TaskCard task={task} recipient={person.full_name} to={`${family}/tasks/${task.id}`} key={task.id} />)}
        </div> : <Empty title="برای امروز وظیفه‌ای ثبت نشده است" />}</DataState> : <Empty title="وظایف پس از ثبت پرونده نمایش داده می‌شوند" />}
      </Section>
      <Section title="درخواست‌های فعال" to={`${family}/requests`}>
        <DataState resource={requests}>{(items) => <HomeRequests items={items.filter(openRequest)} base={family} />}</DataState>
      </Section>
      <Section title="قرارهای پیش رو" to={`${family}/requests?status=Confirmed`}>
        <DataState resource={requests}>{(items) => <HomeRequests items={items.filter((item) =>
          item.status === "Confirmed" && (!item.ends_at || Date.parse(item.ends_at) >= now),
        )} base={family} empty="قرار پذیرفته‌شده‌ای برای پیش رو ندارید" />}</DataState>
      </Section>
    </div>
  </Screen>;
}

function HomeRequests({ items, base, empty = "درخواستی برای نمایش وجود ندارد" }: { items: CareRequest[]; base: string; empty?: string }) {
  return items.length ? <div className="stack">{items.slice(0, 3).map((request) =>
    <RequestCard request={request} key={request.id} to={`${base}/requests/${request.id}`} />)}</div> : <Empty title={empty} />;
}

export function CaregiverDashboard() {
  const { user } = useAuth();
  const [day] = useState(today);
  const [now] = useState(Date.now);
  const incoming = useResource<CareRequest[]>(query("/care-requests", { status: "Submitted" }));
  const schedule = useResource<Schedule>(query("/caregivers/me/schedule", { include_completed: false }));
  const tasks = useResource<Task[]>(query("/tasks/assigned", { date: day }));
  const missingProfile = schedule.error && "status" in schedule.error && schedule.error.status === 404;
  return <Screen title={`خسته نباشید ${user?.full_name ?? ""} عزیز`}
    hint={`${showDate(day)}${tasks.data ? ` · ${number(tasks.data.filter((task) => task.status === "Pending").length)} وظیفه باقی‌مانده` : ""}`}>
    <div className="dashboard-grid grid">
      <div className="stack">
        <DataState resource={incoming}>{(items) => items.length ? <Link className="record incoming" to={`${caregiver}/requests?status=Submitted`}>
          <div className="record-body"><h2>{number(items.length)} درخواست خدمت جدید</h2><p>{items[0].recipient_name} · <BookingWindow {...items[0]} /></p></div>
          <span className="badge-solid">بررسی <ChevronLeft size={14} /></span>
        </Link> : null}</DataState>
        {missingProfile ? <div className="hero"><CalendarDays size={23} /><h2>پروفایل مراقبت شما ثبت نشده است</h2>
          <p>برای ثبت مهارت‌ها و زمان‌های کاری با مسئول مرکز هماهنگ کنید.</p>
        </div> : <DataState resource={schedule}>{(data) => {
          const upcoming = (start: string | null, end: string | null) => !start || Date.parse(end ?? start) >= now;
          const next = data.scheduled_requests.find((item) => item.status === "In Progress")
            ?? data.scheduled_requests.find((item) => item.status === "Confirmed" && upcoming(item.starts_at, item.ends_at));
          return <div className="hero shift">
            <div className="hero-line"><CalendarDays size={19} />{next ? <span className="status peach">{next.status === "In Progress" ? "خدمت در حال انجام" : "شیفت بعدی"}</span> : null}</div>
            <h2>{next ? `${next.recipient_name} · ${data.approx_zone}` : "برنامهٔ کاری شما"}</h2>
            <p>{next ? <BookingWindow {...next} /> : "شیفت فعال یا پیش رو ثبت نشده است."}</p>
            <Link className="btn inverse" to={`${caregiver}/schedule`}>مشاهدهٔ برنامهٔ کاری</Link>
          </div>;
        }}</DataState>}
      </div>
      <Section title="وظایف محول‌شده امروز" to={`${caregiver}/tasks`} link="همهٔ وظایف">
        <DataState resource={tasks}>{(items) => items.length ? <div className="stack">{items.slice(0, 5).map((task) =>
          <TaskCard task={task} to={`${caregiver}/tasks/${task.id}`} key={task.id} />)}</div>
          : <Empty title="برای امروز وظیفه‌ای به شما محول نشده است" />}</DataState>
      </Section>
    </div>
  </Screen>;
}

export function CenterManagerDashboard() {
  const { user } = useAuth();
  const [day] = useState(today);
  const directory = useResource<ManagedCaregiver[]>("/center/caregivers");
  const requests = useResource<CareRequest[]>("/care-requests");
  return <Screen title={`سلام ${user?.full_name ?? ""}`} hint={`مرکز مراقبتی · ${showDate(day)}`}>
    <div className="dashboard-grid grid">
      <div className="stack">
        <DataState resource={directory}>{(people) => <DataState resource={requests}>{(items) =>
          <div className="metrics manager-metrics">
            <Metric value={people.filter((item) => item.is_active).length} tone="brand" label="مراقب فعال مرکز" to={`${manager}/caregivers?is_active=true`} />
            <Metric value={items.filter((item) => item.status === "Submitted").length} tone="warning" label="درخواست در انتظار" to={`${manager}/requests?status=Submitted`} />
            <Metric value={items.filter((item) => item.status === "In Progress").length} tone="peach" label="خدمت در حال انجام" to={query(`${manager}/requests`, { status: "In Progress" })} />
            <Metric value={items.filter((item) => item.status === "Completed").length} tone="success" label="خدمت پایان‌یافته" to={`${manager}/requests?status=Completed`} />
          </div>}</DataState>}</DataState>
        <div className="split quick-actions"><Link className="btn primary" to={`${manager}/caregivers/new`}><Plus size={18} />ثبت مراقب جدید</Link>
          <Link className="btn secondary" to={`${manager}/schedules`}><CalendarDays size={18} />پایش تقویم</Link></div>
      </div>
      <Section title="درخواست‌های اخیر نیازمند نظارت" to={`${manager}/requests`}>
        <DataState resource={requests}>{(items) => <HomeRequests base={manager} items={items.filter(openRequest)
          .sort((left, right) => Date.parse(right.updated_at) - Date.parse(left.updated_at))} />}</DataState>
      </Section>
    </div>
  </Screen>;
}

function Metric({ value, label, tone, to }: { value: number; label: string; tone: string; to: string }) {
  return <Link className={`metric ${tone}`} to={to}><strong>{number(value)}</strong><span>{label}</span></Link>;
}

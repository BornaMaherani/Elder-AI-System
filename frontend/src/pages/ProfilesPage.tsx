import { useState } from "react";
import { ChevronLeft, Heart, Pencil, Plus, Trash2 } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ActionForm, DataState, Empty, Field, Modal, Screen, Section, SelectField, TextField, field, optional, useResource,
} from "../components/ui";
import { useNotify } from "../components/Workspace";
import { write } from "../services/apiClient";
import type { CareProfile, Contact, Profile } from "../types/api";
import { ascii, localPhone, number } from "../utils/locale";

const base = "/dashboard/family";
const profiles = `${base}/profiles`;
const contactTypes = { responsible: "فرد مسئول", emergency: "تماس اضطراری" };

export function ProfilesPage() {
  const resource = useResource<Profile[]>("/profiles");
  return <Screen title="عزیزان من" hint="پرونده‌های مراقبت خانواده" action={<Link className="btn primary" to={`${profiles}/new`}><Plus size={18} />افزودن پرونده</Link>}>
    <DataState resource={resource}>{(items) => items.length ? <div className="grid">
      {items.map((item) => <Link className="record" key={item.id} to={`${profiles}/${item.id}`}>
        <span className="tile peach"><Heart size={20} /></span><div className="record-body"><h2>{item.full_name}</h2><p>{number(item.age)} ساله</p></div><ChevronLeft size={17} />
      </Link>)}
    </div> : <Empty title="هنوز پرونده‌ای ثبت نشده است"><Link className="text-link" to={`${profiles}/new`}>ثبت اولین پرونده</Link></Empty>}</DataState>
  </Screen>;
}

export function ProfileDetails({ profile }: { profile: CareProfile }) {
  return <dl className="panel details">
    <div><dt>سن</dt><dd>{number(profile.age)} سال</dd></div>
    <div><dt>نیازهای مراقبتی</dt><dd>{profile.care_needs || "ثبت نشده"}</dd></div>
    <div><dt>برنامهٔ روزانه</dt><dd>{profile.daily_routine || "ثبت نشده"}</dd></div>
    <div><dt>فعالیت‌های ضروری</dt><dd>{profile.required_activities || "ثبت نشده"}</dd></div>
  </dl>;
}

export function ProfilePage() {
  const { id } = useParams();
  const resource = useResource<Profile>(`/profiles/${id}`);
  const notify = useNotify();
  const [dialog, setDialog] = useState<{ kind: "new" | "edit" | "delete"; opener: HTMLButtonElement; contact?: Contact }>();
  const path = `/profiles/${id}/contacts`;
  async function saveContact(data: FormData) {
    if (dialog?.kind === "delete") {
      await write(`${path}/${dialog.contact?.id}`, "DELETE");
    } else if (dialog?.kind === "edit") {
      await write(`${path}/${dialog.contact?.id}`, "PATCH", contactInput(data));
    } else {
      await write(path, "POST", contactInput(data));
    }
    notify(dialog?.kind === "delete" ? "مخاطب حذف شد." : "اطلاعات مخاطب ذخیره شد.");
    setDialog(undefined);
    resource.reload();
  }
  return <Screen title={resource.data?.full_name ?? "پروندهٔ سالمند"} back={profiles}>
    <DataState resource={resource}>{(profile) => <>
      <div className="hero identity"><span className="tile peach"><Heart size={23} /></span><div><h2>{profile.full_name}</h2>
        <p>{number(profile.age)} ساله</p></div><Link className="btn inverse" to={`${profiles}/${id}/edit`}>ویرایش پرونده</Link></div>
      <div className="grid dashboard-grid">
        <Section title="جزئیات مراقبت"><ProfileDetails profile={profile} />
          <div className="split"><Link className="btn secondary" to={`${base}/tasks?profile=${id}`}>وظایف پرونده</Link>
            <Link className="btn peach" to={`${base}/tasks/new?profile=${id}`}><Plus size={16} />افزودن وظیفه</Link></div>
        </Section>
        <Section title="تماس‌های ضروری">
          <div className="stack">
            {profile.contacts.map((contact) => <article className="record" key={contact.id}>
              <div className="record-body"><h3>{contact.full_name || contactTypes[contact.contact_type]}</h3>
                <p>{contact.relationship_to_recipient && `${contact.relationship_to_recipient} · `}<bdi>{contact.phone}</bdi></p>
              </div>
              <button type="button" className="icon-btn" aria-label="ویرایش مخاطب" onClick={(event) => setDialog({ kind: "edit", contact, opener: event.currentTarget })}><Pencil size={17} /></button>
              <button type="button" className="icon-btn" aria-label="حذف مخاطب" disabled={profile.contacts.length < 2}
                title={profile.contacts.length < 2 ? "پرونده باید حداقل یک مخاطب داشته باشد." : undefined}
                onClick={(event) => setDialog({ kind: "delete", contact, opener: event.currentTarget })}><Trash2 size={17} /></button>
            </article>)}
            <button type="button" className="btn secondary" onClick={(event) => setDialog({ kind: "new", opener: event.currentTarget })}><Plus size={18} />افزودن مخاطب</button>
          </div>
        </Section>
      </div>
    </>}</DataState>
    {dialog && <Modal title={dialog.kind === "delete" ? "حذف مخاطب" : dialog.kind === "edit" ? "ویرایش مخاطب" : "افزودن مخاطب"}
      close={() => setDialog(undefined)} opener={dialog.opener}>
      <ActionForm action={saveContact} submit={dialog.kind === "delete" ? "تأیید حذف" : "ذخیرهٔ مخاطب"} tone={dialog.kind === "delete" ? "danger" : "primary"}>
        {dialog.kind === "delete" ? <p>این مخاطب از پرونده حذف می‌شود.</p> : <ContactFields contact={dialog.contact} />}
      </ActionForm>
    </Modal>}
  </Screen>;
}

function ContactFields({ contact }: { contact?: Contact }) {
  return <>
    <Field name="contact_name" label="نام مخاطب (اختیاری)" defaultValue={contact?.full_name ?? ""} minLength={2} maxLength={120} />
    <Field name="phone" label="شماره تماس" type="tel" dir="ltr" defaultValue={contact?.phone} required maxLength={32} />
    <Field name="relationship" label="نسبت با سالمند (اختیاری)" defaultValue={contact?.relationship_to_recipient ?? ""} maxLength={80} />
    <SelectField name="contact_type" label="نوع تماس" defaultValue={contact?.contact_type}>
      <option value="responsible">فرد مسئول</option><option value="emergency">تماس اضطراری</option>
    </SelectField>
  </>;
}

function contactInput(data: FormData) {
  const phone = localPhone(field(data, "phone"));
  if (!/^\+?[0-9]{8,15}$/.test(phone)) throw new Error("شماره تماس معتبر را وارد کنید.");
  return { full_name: optional(data, "contact_name"), phone, relationship_to_recipient: optional(data, "relationship"), contact_type: field(data, "contact_type") };
}

export function ProfileEditor() {
  const { id } = useParams();
  const resource = useResource<Profile>(id ? `/profiles/${id}` : null);
  const navigate = useNavigate();
  const notify = useNotify();
  const editor = (profile?: Profile) => <ActionForm className="form panel editor" submit={profile ? "ذخیرهٔ تغییرات" : "ثبت پرونده"} action={async (data) => {
    const age = Number(ascii(field(data, "age")));
    if (!Number.isInteger(age) || age < 1 || age > 130) throw new Error("سن باید یک عدد کامل بین ۱ تا ۱۳۰ باشد.");
    const details = {
      full_name: field(data, "full_name"), age, care_needs: optional(data, "care_needs"),
      daily_routine: optional(data, "daily_routine"), required_activities: optional(data, "required_activities"),
    };
    const saved = profile
      ? await write<Profile>(`/profiles/${profile.id}`, "PATCH", details)
      : await write<Profile>("/profiles", "POST", { ...details, contacts: [contactInput(data)] });
    notify(profile ? "تغییرات پرونده ذخیره شد." : "پروندهٔ مراقبت ثبت شد.");
    navigate(`${profiles}/${saved.id}`, { replace: true });
  }}>
    <Field name="full_name" label="نام و نام خانوادگی سالمند" required minLength={2} maxLength={120} defaultValue={profile?.full_name} />
    <Field name="age" label="سن" inputMode="numeric" required maxLength={3} defaultValue={profile?.age} />
    <TextField name="care_needs" label="نیازهای مراقبتی" value={profile?.care_needs} />
    <TextField name="daily_routine" label="برنامهٔ روزانه" value={profile?.daily_routine} />
    <TextField name="required_activities" label="فعالیت‌های ضروری" value={profile?.required_activities} />
    {!profile && <fieldset className="contact-fields"><legend>تماس ضروری</legend><ContactFields /></fieldset>}
  </ActionForm>;
  return <Screen title={id ? "ویرایش پرونده" : "افزودن پروندهٔ سالمند"} back={id ? `${profiles}/${id}` : profiles}>
    {id ? <DataState resource={resource}>{editor}</DataState> : editor()}
  </Screen>;
}

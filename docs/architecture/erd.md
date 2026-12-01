# ERD پایگاه دادهٔ مراقبت خانگی

این طرح، مدل منطقی و فیزیکی اولیهٔ فاز دوم را برای کاربران، نقش‌ها، پروندهٔ افراد تحت مراقبت، وظایف، مراقبان و درخواست‌های خدمت نشان می‌دهد. مخاطبان مسئول، مهارت‌ها، زمان‌های آزاد، گزارش خام روزانه و رویدادهای امنیتی برای پشتیبانی از همین جریان‌ها مدل شده‌اند.

## موجودیت‌ها و روابط

[نسخهٔ تصویری ERD](erd.svg)

```mermaid
erDiagram
    roles ||--o{ users : assigns
    users ||--o{ care_recipients : owns
    users o|--o| caregivers : account_for
    users ||--o| center_managers : account_for
    care_centers ||--o{ center_managers : has
    care_centers ||--o{ caregivers : lists
    caregivers ||--o{ caregiver_skills : has
    skills ||--o{ caregiver_skills : classifies
    caregivers ||--o{ caregiver_availabilities : offers
    care_recipients ||--o{ care_contacts : has
    care_recipients ||--o{ care_tasks : has
    users ||--o{ care_tasks : defines
    users ||--o{ care_tasks : responsible_for
    care_tasks ||--o{ task_status_events : records
    users o|--o{ task_status_events : records
    care_recipients ||--o{ service_requests : receives
    users ||--o{ service_requests : submits
    caregivers ||--o{ service_requests : receives
    service_requests ||--o{ daily_reports : includes
    users ||--o{ daily_reports : writes
    users o|--o{ security_audit_logs : subject_of

    roles {
        string code PK
    }
    users {
        int id PK
        string username UK
        string role_code FK
        string password_hash
        string full_name
        boolean is_active
        int failed_login_attempts
        datetime locked_until
        datetime created_at
    }
    care_centers {
        int id PK
        string name
    }
    center_managers {
        int user_id PK, FK
        string role_code FK
        int center_id FK
    }
    caregivers {
        int id PK
        int user_id FK, UK "nullable"
        string role_code FK
        int center_id FK
        string full_name
        string approximate_area
        text experience
        boolean is_active
    }
    skills {
        int id PK
        string name UK
    }
    caregiver_skills {
        int caregiver_id PK, FK
        int skill_id PK, FK
    }
    caregiver_availabilities {
        int id PK
        int caregiver_id FK
        datetime starts_at
        datetime ends_at
    }
    care_recipients {
        int id PK
        int owner_user_id FK
        string owner_role_code FK
        string full_name
        date birth_date
        string approximate_area
        text care_needs
        text daily_plan
        boolean is_active
        datetime created_at
    }
    care_contacts {
        int id PK
        int care_recipient_id FK
        string full_name
        string phone
        string relationship
    }
    care_tasks {
        int id PK
        int care_recipient_id FK
        int responsible_user_id FK
        int created_by_user_id FK
        string title
        string kind
        string importance
        datetime scheduled_at
        string medication_name
        text instructions
        datetime created_at
    }
    task_status_events {
        int id PK
        int task_id FK
        int changed_by_user_id FK "nullable for system events"
        string source
        string status
        datetime changed_at
    }
    service_requests {
        int id PK
        int care_recipient_id FK
        int requester_user_id FK
        int caregiver_id FK
        text need_description
        string approximate_area
        datetime starts_at
        datetime ends_at
        string status
        datetime submitted_at
    }
    daily_reports {
        int id PK
        int service_request_id FK
        int author_user_id FK
        text task_summary
        text observations
        text follow_up
        datetime created_at
    }
    security_audit_logs {
        int id PK
        int user_id FK "nullable"
        string event_type
        datetime occurred_at
    }
```

کاردینالیتی پیوند حساب و پروفایل مراقب در هر دو سمت **صفر یا یک** است. مرکز می‌تواند ابتدا پروفایل را ثبت کند و بعد آن را به یک حساب مراقب وصل کند. رابطه‌های «ایجادکنندهٔ وظیفه» و «مسئول اجرا» کلید خارجی مجزا دارند.

## قیود و تصمیم‌های طراحی

| موضوع | قاعده |
| --- | --- |
| حساب و نقش | هر حساب دقیقاً یک نقش دارد. سه کد ثابت `family`، `caregiver` و `center_manager` در مهاجرت اولیه درج می‌شوند. کلیدهای خارجی مرکب، نقش مالک پرونده، حساب مراقب و مدیر مرکز را کنترل می‌کنند. مدیر در مدل اولیه عضو یک مرکز است. نام کاربری یکتا و دادهٔ گذرواژه فقط در ستون هش ذخیره می‌شود. |
| پرونده و درخواست | هر پرونده یک مالک خانوادگی دارد. کلید خارجی مرکب `(care_recipient_id, requester_user_id)` درخواست را به همان پرونده و مالک وصل می‌کند. تماس‌های مسئول جداگانه ذخیره می‌شوند. ثبت نهایی پرونده باید همراه حداقل یک تماس معتبر، در یک تراکنش در سرویس پرونده انجام شود. |
| وظایف و تاریخچه | زمان، مسئول، عنوان و اهمیت در وظیفه ثبت می‌شوند. نوع وظیفه می‌تواند یادآوری دارو، تغذیه، پیاده‌روی، ملاقات یا فعالیت دیگر باشد. نام دارو فقط برای یادآوری دارو ثبت می‌شود. نمای `care_task_current_status` وضعیت اولیهٔ `pending` یا آخرین رویداد به ترتیب `changed_at, id` را نشان می‌دهد. رویداد انسانی به شناسهٔ کاربر نیاز دارد و رویداد خودکار منبع `system` دارد. |
| مهارت و زمان آزاد | مهارت رابطهٔ چندبه‌چند با مراقب دارد و بازه‌های آزاد به‌صورت مستقل ذخیره می‌شوند. اطلاعات مکانی در سطح منطقهٔ تقریبی است. |
| چرخهٔ خدمت و تقویم | وضعیت اولیه `submitted` است و حالت‌های دیگر `confirmed`، `in_progress`، `completed`، `cancelled` و `rejected` هستند. بازهٔ نیمه‌باز `[starts_at, ends_at)` اجازه می‌دهد دو نوبت پشت سر هم ثبت شوند. درخواست‌های تأییدشده، در حال انجام و پایان‌یافته برای یک مراقب نمی‌توانند هم‌پوشانی داشته باشند. تقویم از همین درخواست‌ها خوانده می‌شود. |
| سوابق مراقبت | گزارش خام به درخواست خدمت و حساب نویسنده متصل است و از طریق درخواست در پروندهٔ فرد قابل پیگیری است. زمان‌های مطلق با UTC ذخیره می‌شوند. |

قواعدی که به کاربر واردشده یا ترتیب اجرای عملیات وابسته‌اند در سرویس‌های کاربردی اعمال می‌شوند. از جمله مجوز تغییر وضعیت وظیفه، دسترسی مراقب تخصیص‌یافته، عضویت مدیریتی مرکز، محدود کردن پذیرش به بازهٔ آزاد و مسیرهای مجاز تغییر وضعیت درخواست. کلیدهای خارجی و قیود پایگاه داده از یکپارچگی داده پشتیبانی می‌کنند.

مهاجرت Alembic منبع ایجاد ساختار پایگاه داده است. جلوگیری از تداخل تقویم در SQLite با تریگر روی درج و تغییر و در PostgreSQL با قید عدم هم‌پوشانی اعمال می‌شود. در PostgreSQL برای این قید از بازه‌های داخلی GiST استفاده می‌شود و فعال‌سازی افزونه لازم نیست.

## تطبیق با مستندات

| مرجع | پوشش در طرح |
| --- | --- |
| SRS، `BR-01..06`، `DR-02`، `FR-FAM-01..04`، `FR-TASK-01..04` | نقش یکتا، پروندهٔ متعلق به خانواده، تماس‌های مسئول، یادآوری دارو، وظیفهٔ زمان‌دار و تاریخچهٔ تغییر وضعیت |
| SRS، `BR-07..09`، `DR-03`، `FR-FAM-05..08`، `FR-CRG-01..04`، `FR-MGR-01..02` | ورودی نیاز خانواده، مهارت، منطقهٔ تقریبی، بازه‌های آزاد، درخواست و تقویم مراقب |
| SRS، `DR-01`، `FR-CRG-05` | نگهداری متن گزارش روزانه همراه زمان و ارتباط با درخواست و پرونده |
| UML و نقشهٔ راه | `submitted` همان وضعیت اولیه‌ای است که در UML با `Requested` آمده است. `rejected` از مسیر «رد درخواست» در SRS و UML می‌آید و از `cancelled` جداست. `pending` وضعیت اولیهٔ وظیفه است و از `missed` بعد از سررسید جدا می‌ماند. |
| C4، سند فاز دوم و Risk | بک‌اند FastAPI، اتصال SQLAlchemy و پشتیبانی از SQLite/PostgreSQL. مالکیت پرونده، جلوگیری از هم‌پوشانی نوبت و ثبت زمان و عامل تغییر وضعیت به ریسک‌های دسترسی و قابل‌ردیابی بودن داده مربوط‌اند. |

زمان‌بند و تحویل اعلان، انتخاب گیرندگان هشدار، تطبیق با هوش مصنوعی، بازخورد و تحلیل مرکز در توسعهٔ گردش کار مربوط خود تکمیل می‌شوند. ثبت نقش و مالکیت در این طرح، پایهٔ پیاده‌سازی احراز هویت و مجوزدهی در API است.

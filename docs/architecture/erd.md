# ERD پایگاه دادهٔ مراقبت خانگی

این نمودار ساختار اجراشده پس از KAN-29 را نشان می‌دهد. مدل‌های برنامه در `backend/app/models/domain.py` و مهاجرت‌ها در `backend/migrations/versions` قرار دارند.

[نسخهٔ تصویری ERD](erd.svg)

```mermaid
erDiagram
    users ||..o{ care_recipients : owns
    care_recipients ||..o{ care_contacts : includes
    users ||..o| caregiver_profiles : has
    care_recipients ||..o{ service_requests : requested_for
    users ||..o{ service_requests : submits
    users ||..o{ service_requests : serves
    care_recipients ||..o{ daily_tasks : has
    users ||..o{ daily_tasks : assigned_to
    users o|..o{ daily_tasks : last_updated_by
    daily_tasks ||..o{ task_status_events : records
    users o|..o{ task_status_events : records
    care_recipients ||..o{ daily_reports : has
    users ||..o{ daily_reports : writes
    service_requests ||..o| reviews : receives
    users ||..o{ reviews : writes
    users o|..o{ security_audit_logs : username_lookup

    security_audit_logs {
        int id PK
        string username
        string event_type
        text details
        datetime created_at
    }

    users {
        int id PK
        string username UK
        string password_hash
        enum role
        string full_name
        string phone
        int failed_login_attempts
        datetime locked_until
        datetime created_at
    }

    care_recipients {
        int id PK
        int family_user_id FK
        string full_name
        int age
        text care_needs
        text daily_routine
        text required_activities
        text emergency_contacts
        datetime created_at
    }

    care_contacts {
        int id PK
        int recipient_id FK
        string full_name
        string phone
        string relationship_to_recipient
        string contact_type
    }

    caregiver_profiles {
        int id PK
        int user_id FK, UK
        text skills
        int experience_years
        string approx_zone
        text available_slots
        text booked_slots
        boolean is_active
    }

    daily_reports {
        int id PK
        int recipient_id FK
        int caregiver_user_id FK
        text report_text
        text observed_changes
        boolean needs_follow_up
        datetime created_at
    }

    daily_tasks {
        int id PK
        int recipient_id FK
        int assigned_caregiver_id FK
        string title
        string task_type
        datetime due_time
        string medication_name
        text instructions
        enum priority
        enum status
        boolean delay_alert_sent
        int last_updated_by_id FK
        datetime last_updated_at
    }

    service_requests {
        int id PK
        int recipient_id FK
        int family_user_id FK
        int caregiver_user_id FK
        string scheduled_slot
        datetime starts_at
        datetime ends_at
        text notes
        enum status
        text status_reason
        datetime created_at
        datetime updated_at
    }

    reviews {
        int id PK
        int service_request_id FK, UK
        int family_user_id FK
        int rating
        text comment
        datetime created_at
    }

    task_status_events {
        int id PK
        int task_id FK
        enum status
        int changed_by_user_id FK
        datetime changed_at
    }
```

## قیود و سازگاری

| موضوع | ساختار اجراشده |
| --- | --- |
| کاربران و نقش‌ها | هر حساب یک مقدار از `UserRole` دارد. کدهای عمومی API همان `family`، `caregiver` و `center_manager` هستند. نام کاربری یکتا و گذرواژه به‌صورت هش است. |
| مالکیت پرونده | درخواست باید به همان خانوادهٔ مالک پرونده متصل باشد. PostgreSQL این رابطه را با کلید خارجی مرکب و SQLite آن را با تریگر کنترل می‌کند. کنترل نقش و دسترسی در مسیرهای فعلی API اعمال می‌شود. |
| تقویم | بازه‌های دارای منطقهٔ زمانی به‌صورت UTC ذخیره می‌شوند. رزروهای هم‌نامِ یک مراقب یکتا هستند و بازه‌های دقیق رزروشده برای او نمی‌توانند هم‌پوشانی داشته باشند. بازه نیمه‌باز است و دو نوبت چسبیده مجازند. درخواست‌های قدیمی که فقط `scheduled_slot` دارند با همان عنوان کنترل می‌شوند. ستون `booked_slots` نمای سازگار با API است و هنگام تغییر وضعیت از درخواست‌ها بازسازی می‌شود. |
| وظیفه و گزارش | وضعیت جاری در `daily_tasks` است. هر تغییر وضعیت هم‌زمان در `task_status_events` ثبت می‌شود. عامل خالی به معنی تغییر سیستمی است. مهاجرت، آخرین وضعیت قبلی را در صورت وجود زمان ثبت آن وارد تاریخچه می‌کند. گزارش خام در همان رابطهٔ پرونده و مراقب موجود باقی می‌ماند. |
| مخاطبان و یادآوری دارو | هر ردیف `care_contacts` به یک پرونده تعلق دارد. برنامه و فعالیت موردنیاز در پرونده می‌ماند. نام دارو و دستور ثبت‌شده در مدل وظیفه نگهداری می‌شوند. |
| مهاجرت | `kan23_base` ساختار KAN-23 را ایجاد می‌کند یا ساختار قبلی با همان ستون‌ها را می‌پذیرد. `care_schema` تاریخچه و قیود رزرو را اضافه می‌کند. `kan28_profiles_tasks` مخاطبان ساختاریافته، فعالیت‌ها و فیلدهای یادآوری را اضافه می‌کند. `kan29_caregivers_requests` وضعیت `Rejected`، ستون `is_active` مراقب، `status_reason` درخواست و ایندکس‌های جستجو را اضافه می‌کند. پایگاه داده با مدل اولیهٔ جداگانهٔ شاخهٔ دیتابیس به بازبینی و انتقال دادهٔ مستقل نیاز دارد. |

فیلد `emergency_contacts` برای سازگاری با قرارداد فعلی حفظ شده و در ویرایش مخاطبان همگام می‌شود. مقادیر `ServiceRequestStatus` شامل `Submitted`، `Confirmed`، `In Progress`، `Completed`، `Rejected` و `Cancelled` هستند و مهارت‌ها و بازه‌های آزاد مراقب به‌صورت متن استاندارد جداسازی‌شده با ویرگول همراه با آرایه‌های محاسبه‌شده در API ارائه می‌شوند.

ارتباط `username_lookup` یک پیوند منطقی است. گزارش امنیتی می‌تواند تلاش ورود با نام کاربری ناشناخته را هم ثبت کند و به همین دلیل ستون نام کاربری آن کلید خارجی ندارد.

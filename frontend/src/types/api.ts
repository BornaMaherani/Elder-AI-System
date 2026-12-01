export type UserRole = "family" | "caregiver" | "center_manager";

export interface User {
  id: number;
  username: string;
  role: UserRole;
  full_name: string;
  phone?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
  user: User;
}

export interface Contact {
  id: number;
  full_name: string | null;
  phone: string;
  relationship_to_recipient: string | null;
  contact_type: "responsible" | "emergency";
}

export interface CareProfile {
  id: number;
  full_name: string;
  age: number;
  care_needs: string | null;
  daily_routine: string | null;
  required_activities: string | null;
}

export interface Profile extends CareProfile {
  contacts: Contact[];
}

export type TaskStatus = "Pending" | "Completed" | "Missed" | "Needs Follow-up";
export type TaskType = "medication" | "meal" | "walk" | "visit" | "routine";
export type TaskPriority = "Normal" | "Important";

export interface Task {
  id: number;
  recipient_id: number;
  assigned_caregiver_id: number;
  title: string;
  task_type: TaskType;
  due_time: string;
  priority: TaskPriority;
  status: TaskStatus;
  last_updated_by_id: number | null;
  last_updated_at: string | null;
  medication_name: string | null;
  instructions: string | null;
  scheduling_warning?: { code: string; message: string } | null;
}

export interface TaskSummary {
  total: number;
  completed: number;
  not_completed: number;
  needs_follow_up: number;
  items: Task[];
}

export type RequestStatus = "Submitted" | "Confirmed" | "In Progress" | "Completed" | "Rejected" | "Cancelled";

export interface CareRequest {
  id: number;
  recipient_id: number;
  recipient_name: string | null;
  caregiver_user_id: number;
  caregiver_name: string | null;
  caregiver_approx_zone: string | null;
  scheduled_slot: string;
  starts_at: string | null;
  ends_at: string | null;
  notes: string | null;
  status: RequestStatus;
  status_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface Caregiver {
  id: number;
  user_id: number;
  full_name: string;
  skill_list: string[];
  experience_years: number;
  approx_zone: string;
  available_slot_list: string[];
  booked_slot_list: string[];
  free_slot_list: string[];
  is_active: boolean;
}

export interface ManagedCaregiver extends Caregiver {
  username: string;
  phone: string | null;
}

export interface Schedule {
  caregiver_name: string;
  approx_zone: string;
  is_active: boolean;
  booked_slots: string[];
  free_slots: string[];
  scheduled_requests: (Pick<CareRequest, "recipient_name" | "scheduled_slot" | "starts_at" | "ends_at" | "status"> & { request_id: number })[];
}

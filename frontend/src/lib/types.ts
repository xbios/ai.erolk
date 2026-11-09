/**
 * API sözleşmesi tipleri.
 *
 * Not: Sunucu zaman damgalarını UTC olarak döndürür ancak JSON'da "Z" eki olmadan
 * gelebilir (SQLite). Tarihleri ayrıştırırken her zaman `lib/utils.ts` içindeki
 * `parseApiDate` yardımcısını kullanın.
 */

export type Role = "owner" | "admin" | "member" | "viewer";
export type ProjectStatus = "active" | "archived";
export type TaskStatus = "backlog" | "todo" | "in_progress" | "in_review" | "done";
export type TaskPriority = "low" | "medium" | "high" | "urgent";
export type ServiceStatus = "up" | "down" | "degraded" | "unknown";

export interface UserBrief {
  id: number;
  full_name: string;
  email: string;
}

export interface User extends UserBrief {
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Project {
  id: number;
  key: string;
  name: string;
  description: string;
  status: ProjectStatus;
  owner_id: number;
  owner: UserBrief | null;
  my_role: Role | null;
  member_count: number;
  task_count: number;
  done_count: number;
  created_at: string;
  updated_at: string;
}

export interface Member {
  user: UserBrief;
  role: Role;
  created_at: string;
}

export interface Label {
  id: number;
  name: string;
  color: string;
}

export interface Task {
  id: number;
  project_id: number;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  assignee: UserBrief | null;
  created_by: UserBrief | null;
  due_date: string | null;
  estimate_hours: number | null;
  position: number;
  labels: Label[];
  comment_count: number;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Comment {
  id: number;
  task_id: number;
  body: string;
  author: UserBrief | null;
  created_at: string;
}

export interface Activity {
  id: number;
  action: string;
  message: string;
  entity_type: string | null;
  entity_id: number | null;
  actor: UserBrief | null;
  created_at: string;
}

export interface Service {
  id: number;
  project_id: number;
  project_key: string | null;
  name: string;
  url: string;
  method: string;
  expected_status: number;
  interval_seconds: number;
  is_active: boolean;
  last_checked_at: string | null;
  last_status: ServiceStatus;
  last_status_code: number | null;
  last_latency_ms: number | null;
  last_error: string | null;
  uptime_24h: number | null;
  created_at: string;
}

export interface ServiceCheck {
  id: number;
  status_code: number | null;
  latency_ms: number | null;
  ok: boolean;
  error: string | null;
  checked_at: string;
}

export interface ServiceCheckResult {
  service: Service;
  check: ServiceCheck;
}

export interface StatusCount {
  status: TaskStatus;
  label: string;
  count: number;
}

export interface PriorityCount {
  priority: TaskPriority;
  label: string;
  count: number;
}

export interface ThroughputPoint {
  date: string;
  completed: number;
  created: number;
}

export interface DashboardStats {
  projects: number;
  total_tasks: number;
  open_tasks: number;
  done_tasks: number;
  overdue_tasks: number;
  unassigned_tasks: number;
  completion_rate: number;
  services_total: number;
  services_up: number;
  services_down: number;
}

export interface DashboardOverview {
  stats: DashboardStats;
  status_breakdown: StatusCount[];
  priority_breakdown: PriorityCount[];
  throughput: ThroughputPoint[];
  upcoming_tasks: Task[];
  recent_activity: Activity[];
  services: { total: number; up: number; down: number; unknown: number };
  service_items: Service[];
}

export interface TaskInput {
  title: string;
  description?: string;
  status?: TaskStatus;
  priority?: TaskPriority;
  assignee_id?: number | null;
  due_date?: string | null;
  estimate_hours?: number | null;
  label_ids?: number[];
}

export interface ServiceInput {
  name: string;
  url: string;
  method?: string;
  expected_status?: number;
  interval_seconds?: number;
  is_active?: boolean;
}

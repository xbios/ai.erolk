/**
 * API sözleşmesi tipleri.
 *
 * Not: Sunucu zaman damgalarını UTC olarak döndürür ancak JSON'da "Z" eki olmadan
 * gelebilir (SQLite). Tarihleri ayrıştırırken her zaman `lib/utils.ts` içindeki
 * `parseApiDate` yardımcısını kullanın.
 */

export type Role = "owner" | "admin" | "member" | "viewer";

/**
 * İmleçli sayfa. `next_cursor` doluysa aynı istek `cursor` ile tekrarlanarak sonraki sayfa
 * alınır. `total` yalnızca görev listesinde ve ilk sayfada döner.
 */
export interface Page<T> {
  items: T[];
  next_cursor: string | null;
  total: number | null;
}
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
  /** Servis düşünce otomatik olay görevi açılır. */
  incident_tasks_enabled: boolean;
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

export type LinkKind = "repo" | "local" | "deploy" | "docs" | "design" | "ci" | "other";

export interface ProjectLink {
  id: number;
  project_id: number;
  label: string;
  url: string;
  kind: LinkKind;
  created_at: string;
}

export interface ProjectNote {
  id: number;
  project_id: number;
  title: string;
  body: string;
  author: UserBrief | null;
  /** Postmortem notuysa bağlı olay görevi. */
  incident_task: TaskBrief | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectLinkInput {
  label: string;
  url: string;
  kind: LinkKind;
}

export interface ProjectNoteInput {
  title: string;
  body: string;
}

export type ReleaseEnvironment = "development" | "staging" | "production" | "other";
export type ReleaseStatus = "planned" | "deployed" | "failed" | "rolled_back";

export type NotificationType =
  | "mention"
  | "assigned"
  | "comment"
  | "service_down"
  | "service_recovered"
  | "decision";

export interface AppNotification {
  id: number;
  type: NotificationType;
  message: string;
  is_read: boolean;
  project_id: number;
  task_id: number | null;
  actor: UserBrief | null;
  created_at: string;
}

export interface MilestoneBrief {
  id: number;
  title: string;
  due_date: string | null;
}

export interface Milestone {
  id: number;
  project_id: number;
  title: string;
  description: string;
  due_date: string | null;
  completed_at: string | null;
  task_count: number;
  done_count: number;
  progress: number;
  created_at: string;
  updated_at: string;
}

export interface MilestoneInput {
  title: string;
  description?: string;
  due_date?: string | null;
  completed?: boolean;
}

export interface Release {
  id: number;
  project_id: number;
  version: string;
  environment: ReleaseEnvironment;
  status: ReleaseStatus;
  commit_ref: string | null;
  notes: string;
  deployed_at: string | null;
  /** Production deploy'undan kısa süre sonra bir servis düştü. */
  rollback_candidate: boolean;
  /** Sürüme bağlı görevler: toplam ve tamamlanan. */
  task_count: number;
  done_task_count: number;
  /** Bu sürümü şüpheli gösteren olay görevleri. */
  incidents: TaskBrief[];
  created_by: UserBrief | null;
  created_at: string;
}

export interface ReleaseCollectResult {
  added: number;
  since: string | null;
  release: Release;
}

export interface ReleaseChangelog {
  markdown: string;
  task_count: number;
}

export interface ReleaseBrief {
  id: number;
  version: string;
  environment: ReleaseEnvironment;
  deployed_at: string | null;
}

export interface ReleaseInput {
  version: string;
  environment: ReleaseEnvironment;
  status: ReleaseStatus;
  commit_ref?: string | null;
  notes?: string;
  deployed_at?: string | null;
}

export type DecisionStatus = "proposed" | "accepted" | "rejected" | "deprecated" | "superseded";

export interface DecisionBrief {
  id: number;
  number: number;
  title: string;
  status: DecisionStatus;
}

export interface Decision {
  id: number;
  project_id: number;
  number: number;
  title: string;
  status: DecisionStatus;
  context: string;
  decision: string;
  consequences: string;
  superseded_by: DecisionBrief | null;
  supersedes: DecisionBrief[];
  author: UserBrief | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DecisionInput {
  title: string;
  status?: DecisionStatus;
  context?: string;
  decision?: string;
  consequences?: string;
  /** Yalnızca oluştururken: bu kararın yerine geçtiği karar. */
  supersedes_id?: number | null;
}

export interface DecisionUpdate extends Partial<Omit<DecisionInput, "supersedes_id">> {
  superseded_by_id?: number | null;
}

export interface TaskBrief {
  id: number;
  number: number;
  title: string;
  status: TaskStatus;
}

export interface ChecklistItem {
  id: number;
  task_id: number;
  title: string;
  is_done: boolean;
  position: number;
  created_at: string;
}

export interface TimeEntry {
  id: number;
  task_id: number;
  hours: number;
  note: string;
  spent_on: string;
  user: UserBrief | null;
  created_at: string;
}

export interface TimeEntryInput {
  hours: number;
  note?: string;
  spent_on?: string | null;
}

export interface Task {
  id: number;
  project_id: number;
  /** Proje içindeki sıra numarası; `PROJE-12` biçiminde gösterilir. */
  number: number;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  assignee: UserBrief | null;
  created_by: UserBrief | null;
  milestone: MilestoneBrief | null;
  /** Görevin çıktığı sürüm (tek sürüm). */
  release: ReleaseBrief | null;
  blocked_by: TaskBrief[];
  is_blocked: boolean;
  checklist: ChecklistItem[];
  logged_hours: number;
  due_date: string | null;
  estimate_hours: number | null;
  position: number;
  labels: Label[];
  comment_count: number;
  /** Olay görevi ise düşen servis (servis silindiyse null). */
  incident_service: ServiceBrief | null;
  /** Görevin postmortem notu (varsa). */
  postmortem_note_id: number | null;
  /** Olaydan hemen önce deploy edilen production sürümü (şüpheli). */
  suspected_release: ReleaseBrief | null;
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

export interface ServiceBrief {
  id: number;
  name: string;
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
  /** Süren kesintinin ilk başarısız kontrolü. */
  down_since: string | null;
  /** Servisin açık (tamamlanmamış) olay görevi. */
  open_incident: TaskBrief | null;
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

export interface ServiceHistoryPoint {
  bucket_start: string;
  check_count: number;
  uptime_percent: number;
  average_latency_ms: number | null;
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
  milestone_id?: number | null;
  release_id?: number | null;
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

export interface TelegramStatus {
  configured: boolean;
  bot_username: string | null;
  linked: boolean;
  telegram_username: string | null;
  notifications_enabled: boolean;
  linked_at: string | null;
}

export interface TelegramLinkCode {
  code: string;
  expires_at: string;
  start_command: string;
  deep_link: string | null;
}

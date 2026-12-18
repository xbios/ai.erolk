import type {
  Activity,
  AppNotification,
  AuthResponse,
  Comment,
  DashboardOverview,
  Decision,
  DecisionInput,
  DecisionUpdate,
  Label,
  Member,
  Milestone,
  MilestoneInput,
  Page,
  Project,
  ProjectLink,
  ProjectLinkInput,
  ProjectNote,
  ReleaseChangelog,
  ReleaseCollectResult,
  ProjectNoteInput,
  Release,
  ReleaseInput,
  Role,
  Service,
  ServiceCheck,
  ServiceCheckResult,
  ServiceHistoryPoint,
  ServiceInput,
  Task,
  TaskInput,
  TaskPriority,
  TaskStatus,
  TelegramLinkCode,
  TelegramStatus,
  TimeEntry,
  TimeEntryInput,
  User,
} from "./types";

export interface TaskListParams {
  /** Birden fazla durum verilebilir; dizi tekrarlanan parametre olarak gönderilir. */
  status?: TaskStatus | TaskStatus[];
  priority?: TaskPriority;
  assignee_id?: number;
  milestone_id?: number;
  release_id?: number;
  label_id?: number;
  /** Başlık/açıklama veya görev numarası (12, #12, DEVT-12). */
  q?: string;
  limit?: number;
  cursor?: string | null;
}

/** Bitmemiş görev durumları (engel seçici, "benim işlerim" gibi listeler için). */
export const OPEN_TASK_STATUSES: TaskStatus[] = ["backlog", "todo", "in_progress", "in_review"];

const TOKEN_KEY = "aierol.token";
const BASE_URL = "/api";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

function query(params?: object): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      // FastAPI liste parametreleri tekrarlanan anahtar bekler: ?status=todo&status=done
      for (const item of value) search.append(key, String(item));
      continue;
    }
    search.set(key, String(value));
  }
  const serialized = search.toString();
  return serialized ? `?${serialized}` : "";
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(0, "Sunucuya ulaşılamadı. API çalışıyor mu?");
  }

  if (response.status === 401) {
    clearToken();
    window.dispatchEvent(new Event("aierol:unauthorized"));
  }

  if (!response.ok) {
    let detail = `İstek başarısız oldu (${response.status})`;
    try {
      const payload = await response.json();
      if (typeof payload?.detail === "string") {
        detail = payload.detail;
      } else if (Array.isArray(payload?.detail)) {
        detail = payload.detail
          .map((item: { msg?: string; loc?: string[] }) => item.msg ?? "Geçersiz değer")
          .join(", ");
      }
    } catch {
      // gövde JSON değilse varsayılan mesaj kullanılır
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const body = (value: unknown) => JSON.stringify(value);

export const api = {
  auth: {
    login: (input: { email: string; password: string }) =>
      request<AuthResponse>("/auth/login", { method: "POST", body: body(input) }),
    register: (input: { email: string; password: string; full_name: string }) =>
      request<AuthResponse>("/auth/register", { method: "POST", body: body(input) }),
    me: () => request<User>("/auth/me"),
  },

  users: {
    list: (search?: string) => request<User[]>(`/users${query({ q: search })}`),
  },

  projects: {
    list: (params?: { status?: string; q?: string }) =>
      request<Project[]>(`/projects${query(params)}`),
    get: (id: number) => request<Project>(`/projects/${id}`),
    create: (input: { key: string; name: string; description?: string }) =>
      request<Project>("/projects", { method: "POST", body: body(input) }),
    update: (
      id: number,
      input: {
        name?: string;
        description?: string;
        status?: string;
        incident_tasks_enabled?: boolean;
      },
    ) =>
      request<Project>(`/projects/${id}`, { method: "PATCH", body: body(input) }),
    remove: (id: number) => request<void>(`/projects/${id}`, { method: "DELETE" }),
  },

  members: {
    list: (projectId: number) => request<Member[]>(`/projects/${projectId}/members`),
    add: (projectId: number, input: { email: string; role: Role }) =>
      request<Member>(`/projects/${projectId}/members`, { method: "POST", body: body(input) }),
    updateRole: (projectId: number, userId: number, role: Role) =>
      request<Member>(`/projects/${projectId}/members/${userId}`, {
        method: "PATCH",
        body: body({ role }),
      }),
    remove: (projectId: number, userId: number) =>
      request<void>(`/projects/${projectId}/members/${userId}`, { method: "DELETE" }),
  },

  labels: {
    list: (projectId: number) => request<Label[]>(`/projects/${projectId}/labels`),
  },

  links: {
    list: (projectId: number) => request<ProjectLink[]>(`/projects/${projectId}/links`),
    create: (projectId: number, input: ProjectLinkInput) =>
      request<ProjectLink>(`/projects/${projectId}/links`, {
        method: "POST",
        body: body(input),
      }),
    update: (projectId: number, linkId: number, input: Partial<ProjectLinkInput>) =>
      request<ProjectLink>(`/projects/${projectId}/links/${linkId}`, {
        method: "PATCH",
        body: body(input),
      }),
    remove: (projectId: number, linkId: number) =>
      request<void>(`/projects/${projectId}/links/${linkId}`, { method: "DELETE" }),
  },

  notes: {
    list: (projectId: number) => request<ProjectNote[]>(`/projects/${projectId}/notes`),
    create: (projectId: number, input: ProjectNoteInput) =>
      request<ProjectNote>(`/projects/${projectId}/notes`, {
        method: "POST",
        body: body(input),
      }),
    update: (projectId: number, noteId: number, input: Partial<ProjectNoteInput>) =>
      request<ProjectNote>(`/projects/${projectId}/notes/${noteId}`, {
        method: "PATCH",
        body: body(input),
      }),
    remove: (projectId: number, noteId: number) =>
      request<void>(`/projects/${projectId}/notes/${noteId}`, { method: "DELETE" }),
  },

  milestones: {
    list: (projectId: number) => request<Milestone[]>(`/projects/${projectId}/milestones`),
    create: (projectId: number, input: MilestoneInput) =>
      request<Milestone>(`/projects/${projectId}/milestones`, {
        method: "POST",
        body: body(input),
      }),
    update: (projectId: number, milestoneId: number, input: Partial<MilestoneInput>) =>
      request<Milestone>(`/projects/${projectId}/milestones/${milestoneId}`, {
        method: "PATCH",
        body: body(input),
      }),
    remove: (projectId: number, milestoneId: number) =>
      request<void>(`/projects/${projectId}/milestones/${milestoneId}`, { method: "DELETE" }),
  },

  releases: {
    list: (projectId: number) => request<Release[]>(`/projects/${projectId}/releases`),
    /** Aynı ortamdaki önceki sürümden beri tamamlanmış, sürümsüz görevleri bağlar. */
    collect: (projectId: number, releaseId: number) =>
      request<ReleaseCollectResult>(`/projects/${projectId}/releases/${releaseId}/collect`, {
        method: "POST",
      }),
    changelog: (projectId: number, releaseId: number) =>
      request<ReleaseChangelog>(`/projects/${projectId}/releases/${releaseId}/changelog`),
    create: (projectId: number, input: ReleaseInput) =>
      request<Release>(`/projects/${projectId}/releases`, {
        method: "POST",
        body: body(input),
      }),
    update: (
      projectId: number,
      releaseId: number,
      input: Partial<ReleaseInput> & { rollback_candidate?: boolean },
    ) =>
      request<Release>(`/projects/${projectId}/releases/${releaseId}`, {
        method: "PATCH",
        body: body(input),
      }),
    remove: (projectId: number, releaseId: number) =>
      request<void>(`/projects/${projectId}/releases/${releaseId}`, { method: "DELETE" }),
  },

  decisions: {
    list: (projectId: number) => request<Decision[]>(`/projects/${projectId}/decisions`),
    create: (projectId: number, input: DecisionInput) =>
      request<Decision>(`/projects/${projectId}/decisions`, {
        method: "POST",
        body: body(input),
      }),
    update: (projectId: number, decisionId: number, input: DecisionUpdate) =>
      request<Decision>(`/projects/${projectId}/decisions/${decisionId}`, {
        method: "PATCH",
        body: body(input),
      }),
    remove: (projectId: number, decisionId: number) =>
      request<void>(`/projects/${projectId}/decisions/${decisionId}`, { method: "DELETE" }),
  },

  tasks: {
    /** Tek sayfa (varsayılan 50, en fazla 200). Sonraki sayfa için `cursor: page.next_cursor`. */
    list: (projectId: number, params?: TaskListParams) =>
      request<Page<Task>>(`/projects/${projectId}/tasks${query(params)}`),
    /**
     * Filtreye uyan tüm görevler (imleçle sayfa sayfa). Yalnızca sınırlı kümeler için
     * (ör. bir milestone'un görevleri); proje genelinde `list` + "Daha fazla yükle" kullanın.
     */
    listAll: async (projectId: number, params?: Omit<TaskListParams, "cursor" | "limit">) => {
      const tasks: Task[] = [];
      let cursor: string | null = null;
      do {
        const page: Page<Task> = await request<Page<Task>>(
          `/projects/${projectId}/tasks${query({ ...params, limit: 200, cursor })}`,
        );
        tasks.push(...page.items);
        cursor = page.next_cursor;
      } while (cursor);
      return tasks;
    },
    get: (id: number) => request<Task>(`/tasks/${id}`),
    create: (projectId: number, input: TaskInput) =>
      request<Task>(`/projects/${projectId}/tasks`, { method: "POST", body: body(input) }),
    update: (id: number, input: Partial<TaskInput>) =>
      request<Task>(`/tasks/${id}`, { method: "PATCH", body: body(input) }),
    move: (id: number, input: { status: TaskStatus; position: number }) =>
      request<Task>(`/tasks/${id}/move`, { method: "PATCH", body: body(input) }),
    remove: (id: number) => request<void>(`/tasks/${id}`, { method: "DELETE" }),
    /** Postmortem notu taslağı (görev başına bir tane; varsa 409). */
    postmortem: (id: number) =>
      request<ProjectNote>(`/tasks/${id}/postmortem`, { method: "POST" }),
    dependencies: {
      add: (taskId: number, blockedByTaskId: number) =>
        request<Task>(`/tasks/${taskId}/dependencies`, {
          method: "POST",
          body: body({ blocked_by_task_id: blockedByTaskId }),
        }),
      remove: (taskId: number, blockedByTaskId: number) =>
        request<Task>(`/tasks/${taskId}/dependencies/${blockedByTaskId}`, { method: "DELETE" }),
    },
    checklist: {
      add: (taskId: number, title: string) =>
        request<Task>(`/tasks/${taskId}/checklist`, { method: "POST", body: body({ title }) }),
      update: (
        taskId: number,
        itemId: number,
        input: { title?: string; is_done?: boolean },
      ) =>
        request<Task>(`/tasks/${taskId}/checklist/${itemId}`, {
          method: "PATCH",
          body: body(input),
        }),
      remove: (taskId: number, itemId: number) =>
        request<Task>(`/tasks/${taskId}/checklist/${itemId}`, { method: "DELETE" }),
    },
    time: {
      list: (taskId: number) => request<TimeEntry[]>(`/tasks/${taskId}/time`),
      add: (taskId: number, input: TimeEntryInput) =>
        request<TimeEntry>(`/tasks/${taskId}/time`, { method: "POST", body: body(input) }),
      remove: (taskId: number, entryId: number) =>
        request<void>(`/tasks/${taskId}/time/${entryId}`, { method: "DELETE" }),
    },
  },

  comments: {
    list: (taskId: number) => request<Comment[]>(`/tasks/${taskId}/comments`),
    create: (taskId: number, text: string) =>
      request<Comment>(`/tasks/${taskId}/comments`, { method: "POST", body: body({ body: text }) }),
    remove: (commentId: number) =>
      request<void>(`/comments/${commentId}`, { method: "DELETE" }),
  },

  activity: {
    list: (projectId: number, params?: { limit?: number; cursor?: string | null }) =>
      request<Page<Activity>>(`/projects/${projectId}/activity${query(params)}`),
  },

  notifications: {
    list: (params?: { unread_only?: boolean; limit?: number; cursor?: string | null }) =>
      request<Page<AppNotification>>(`/notifications${query(params)}`),
    unreadCount: () => request<{ count: number }>("/notifications/unread-count"),
    markRead: (id: number) =>
      request<AppNotification>(`/notifications/${id}/read`, { method: "PATCH" }),
    markAllRead: () => request<void>("/notifications/read-all", { method: "POST" }),
  },

  telegram: {
    status: () => request<TelegramStatus>("/telegram"),
    createLinkCode: () => request<TelegramLinkCode>("/telegram/link-code", { method: "POST" }),
    update: (input: { notifications_enabled: boolean }) =>
      request<TelegramStatus>("/telegram", { method: "PATCH", body: body(input) }),
    unlink: () => request<void>("/telegram", { method: "DELETE" }),
  },

  services: {
    listAll: () => request<Service[]>("/services"),
    list: (projectId: number) => request<Service[]>(`/projects/${projectId}/services`),
    create: (projectId: number, input: ServiceInput) =>
      request<Service>(`/projects/${projectId}/services`, { method: "POST", body: body(input) }),
    update: (id: number, input: Partial<ServiceInput>) =>
      request<Service>(`/services/${id}`, { method: "PATCH", body: body(input) }),
    remove: (id: number) => request<void>(`/services/${id}`, { method: "DELETE" }),
    check: (id: number) => request<ServiceCheckResult>(`/services/${id}/check`, { method: "POST" }),
    checks: (id: number, params?: { limit?: number; cursor?: string | null }) =>
      request<Page<ServiceCheck>>(`/services/${id}/checks${query(params)}`),
    history: (id: number, hours: number) =>
      request<ServiceHistoryPoint[]>(`/services/${id}/history${query({ hours })}`),
  },

  dashboard: {
    overview: (projectId?: number) =>
      request<DashboardOverview>(`/dashboard/overview${query({ project_id: projectId })}`),
  },

  health: () =>
    request<{
      status: string;
      app: string;
      environment: string;
      version: string;
      time: string;
    }>("/health"),
};

import type {
  Activity,
  AuthResponse,
  Comment,
  DashboardOverview,
  Label,
  Member,
  Project,
  Role,
  Service,
  ServiceCheck,
  ServiceCheckResult,
  ServiceInput,
  Task,
  TaskInput,
  TaskPriority,
  TaskStatus,
  User,
} from "./types";

const TOKEN_KEY = "devtrack.token";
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

function query(params?: Record<string, unknown>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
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
    window.dispatchEvent(new Event("devtrack:unauthorized"));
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
    update: (id: number, input: { name?: string; description?: string; status?: string }) =>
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

  tasks: {
    list: (
      projectId: number,
      params?: {
        status?: TaskStatus;
        priority?: TaskPriority;
        assignee_id?: number;
        label_id?: number;
        q?: string;
      },
    ) => request<Task[]>(`/projects/${projectId}/tasks${query(params)}`),
    get: (id: number) => request<Task>(`/tasks/${id}`),
    create: (projectId: number, input: TaskInput) =>
      request<Task>(`/projects/${projectId}/tasks`, { method: "POST", body: body(input) }),
    update: (id: number, input: Partial<TaskInput>) =>
      request<Task>(`/tasks/${id}`, { method: "PATCH", body: body(input) }),
    move: (id: number, input: { status: TaskStatus; position: number }) =>
      request<Task>(`/tasks/${id}/move`, { method: "PATCH", body: body(input) }),
    remove: (id: number) => request<void>(`/tasks/${id}`, { method: "DELETE" }),
  },

  comments: {
    list: (taskId: number) => request<Comment[]>(`/tasks/${taskId}/comments`),
    create: (taskId: number, text: string) =>
      request<Comment>(`/tasks/${taskId}/comments`, { method: "POST", body: body({ body: text }) }),
    remove: (commentId: number) =>
      request<void>(`/comments/${commentId}`, { method: "DELETE" }),
  },

  activity: {
    list: (projectId: number, limit = 50) =>
      request<Activity[]>(`/projects/${projectId}/activity${query({ limit })}`),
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
    checks: (id: number, limit = 20) =>
      request<ServiceCheck[]>(`/services/${id}/checks${query({ limit })}`),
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

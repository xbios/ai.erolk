import { QueryClient } from "@tanstack/react-query";
import type { TaskStatus } from "./types";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
    mutations: {
      retry: 0,
    },
  },
});

export const queryKeys = {
  projects: ["projects"] as const,
  project: (id: number) => ["project", id] as const,
  tasks: (projectId: number, filters?: Record<string, unknown>) =>
    ["tasks", projectId, filters ?? {}] as const,
  /** Panonun bir durum kolonu (sayfalı). `["tasks", projectId]` önekiyle birlikte geçersizleşir. */
  taskColumn: (projectId: number, status: TaskStatus) =>
    ["tasks", projectId, { status, view: "board" }] as const,
  task: (id: number) => ["task", id] as const,
  timeEntries: (taskId: number) => ["time", taskId] as const,
  comments: (taskId: number) => ["comments", taskId] as const,
  members: (projectId: number) => ["members", projectId] as const,
  labels: (projectId: number) => ["labels", projectId] as const,
  links: (projectId: number) => ["links", projectId] as const,
  notes: (projectId: number) => ["notes", projectId] as const,
  milestones: (projectId: number) => ["milestones", projectId] as const,
  releases: (projectId: number) => ["releases", projectId] as const,
  decisions: (projectId: number) => ["decisions", projectId] as const,
  services: (projectId: number) => ["services", projectId] as const,
  allServices: ["services", "all"] as const,
  activity: (projectId: number) => ["activity", projectId] as const,
  notifications: ["notifications"] as const,
  unreadNotifications: ["notifications", "unread-count"] as const,
  dashboard: (projectId?: number) => ["dashboard", projectId ?? "all"] as const,
  users: ["users"] as const,
  telegram: ["telegram"] as const,
};

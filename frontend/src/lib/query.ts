import { QueryClient } from "@tanstack/react-query";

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
  task: (id: number) => ["task", id] as const,
  comments: (taskId: number) => ["comments", taskId] as const,
  members: (projectId: number) => ["members", projectId] as const,
  labels: (projectId: number) => ["labels", projectId] as const,
  services: (projectId: number) => ["services", projectId] as const,
  allServices: ["services", "all"] as const,
  activity: (projectId: number) => ["activity", projectId] as const,
  dashboard: (projectId?: number) => ["dashboard", projectId ?? "all"] as const,
  users: ["users"] as const,
};

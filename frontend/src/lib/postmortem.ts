import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api } from "./api";
import { queryKeys } from "./query";
import type { Task } from "./types";
import { errorMessage } from "./utils";

/** Proje sayfasında notlar sekmesini açıp notu gösteren adres. */
export function noteUrl(projectId: number, noteId: number): string {
  return `/projects/${projectId}?tab=notes&note=${noteId}`;
}

/** Kapanmış/kapanan olay görevine postmortem önerilir (zorunlu değil). */
export function suggestsPostmortem(task: Task): boolean {
  return task.incident_service !== null && task.postmortem_note_id === null;
}

/** Görev için postmortem taslağı oluşturur ve notu açar. */
export function useCreatePostmortem(projectId: number) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  return useMutation({
    mutationFn: (taskId: number) => api.tasks.postmortem(taskId),
    onSuccess: (note, taskId) => {
      void queryClient.invalidateQueries({ queryKey: ["tasks", projectId] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.task(taskId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.notes(projectId) });
      void queryClient.invalidateQueries({ queryKey: ["activity", projectId] });
      toast.success("Postmortem taslağı oluşturuldu");
      navigate(noteUrl(projectId, note.id));
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}

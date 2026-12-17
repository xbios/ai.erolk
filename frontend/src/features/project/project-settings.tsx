import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { AlertTriangle, Siren } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { Dialog } from "../../components/ui/dialog";
import { Field, Input, Select, Textarea } from "../../components/ui/form";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { Project } from "../../lib/types";
import { errorMessage } from "../../lib/utils";

const schema = z.object({
  name: z.string().min(2, "En az 2 karakter").max(120),
  description: z.string().max(2000).optional(),
  status: z.enum(["active", "archived"]),
});

type SettingsValues = z.infer<typeof schema>;

export function ProjectSettings({
  project,
  canManage,
  isOwner,
}: {
  project: Project;
  canManage: boolean;
  isOwner: boolean;
}) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [deleteOpen, setDeleteOpen] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SettingsValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: project.name,
      description: project.description,
      status: project.status,
    },
  });

  const save = useMutation({
    mutationFn: (values: SettingsValues) => api.projects.update(project.id, values),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.project(project.id), updated);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success("Proje güncellendi");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const toggleIncidents = useMutation({
    mutationFn: (enabled: boolean) =>
      api.projects.update(project.id, { incident_tasks_enabled: enabled }),
    onSuccess: (updated) => {
      queryClient.setQueryData(queryKeys.project(project.id), updated);
      toast.success(
        updated.incident_tasks_enabled ? "Olay görevleri açıldı" : "Olay görevleri kapatıldı",
      );
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: () => api.projects.remove(project.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success("Proje silindi");
      navigate("/projects", { replace: true });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHeader title="Proje bilgileri" description="Ad, açıklama ve arşiv durumu." />
        <CardContent>
          <form
            className="space-y-4"
            onSubmit={handleSubmit((values) => save.mutate(values))}
          >
            <div className="grid gap-4 sm:grid-cols-[140px_1fr]">
              <Field label="Anahtar">
                <Input value={project.key} disabled className="font-mono" />
              </Field>
              <Field label="Proje adı" htmlFor="project-name" error={errors.name?.message}>
                <Input id="project-name" disabled={!canManage} {...register("name")} />
              </Field>
            </div>

            <Field label="Açıklama" htmlFor="project-description" error={errors.description?.message}>
              <Textarea
                id="project-description"
                rows={4}
                disabled={!canManage}
                {...register("description")}
              />
            </Field>

            <Field label="Durum" htmlFor="project-status">
              <Select id="project-status" disabled={!canManage} {...register("status")}>
                <option value="active">Aktif</option>
                <option value="archived">Arşivlendi</option>
              </Select>
            </Field>

            {canManage ? (
              <div className="flex justify-end">
                <Button type="submit" loading={save.isPending}>
                  Değişiklikleri kaydet
                </Button>
              </div>
            ) : (
              <p className="text-[11px] text-slate-400">
                Proje ayarlarını yalnızca yöneticiler değiştirebilir.
              </p>
            )}
          </form>
        </CardContent>
      </Card>

      <div className="space-y-4">
        <Card>
          <CardHeader title="Proje sahibi" />
          <CardContent className="pt-1 text-sm text-slate-700">
            {project.owner?.full_name ?? "—"}
            <p className="mt-0.5 text-[11px] text-slate-400">{project.owner?.email}</p>
            <p className="mt-3 text-[11px] text-slate-500">
              Oluşturulma: {new Date(project.created_at).toLocaleDateString("tr-TR")}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader
            title="Olay görevi"
            description="Servis düşünce izleme otomatik görev açar."
          />
          <CardContent className="pt-1">
            <label
              className={
                canManage
                  ? "flex cursor-pointer items-start gap-2.5"
                  : "flex cursor-not-allowed items-start gap-2.5 opacity-60"
              }
            >
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                checked={project.incident_tasks_enabled}
                disabled={!canManage || toggleIncidents.isPending}
                onChange={(event) => toggleIncidents.mutate(event.target.checked)}
              />
              <span className="text-xs leading-relaxed text-slate-600">
                <span className="flex items-center gap-1 font-medium text-slate-800">
                  <Siren className="h-3.5 w-3.5 text-rose-500" />
                  Servis düşünce olay görevi aç
                </span>
                Art arda başarısız kontrolde servise bağlı, acil öncelikli bir görev açılır. Açık
                olay varken yenisi açılmaz; servis düzelince kesinti süresi göreve yorum olarak
                eklenir.
              </span>
            </label>
          </CardContent>
        </Card>

        {isOwner ? (
          <Card className="border-rose-200">
            <CardHeader title="Tehlikeli bölge" description="Bu işlem geri alınamaz." />
            <CardContent>
              <p className="text-xs leading-relaxed text-slate-500">
                Proje; görevleri, yorumları, etkinlik kayıtları ve izlenen servisleriyle birlikte
                kalıcı olarak silinir.
              </p>
              <Button
                variant="danger"
                size="sm"
                className="mt-3"
                icon={<AlertTriangle className="h-3.5 w-3.5" />}
                onClick={() => setDeleteOpen(true)}
              >
                Projeyi sil
              </Button>
            </CardContent>
          </Card>
        ) : null}
      </div>

      <Dialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title="Projeyi sil"
        description={`"${project.name}" kalıcı olarak silinecek.`}
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeleteOpen(false)}>
              Vazgeç
            </Button>
            <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>
              Kalıcı olarak sil
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          Projeye ait {project.task_count} görev ve {project.member_count} üyelik kaydı da silinir.
          Devam etmek istiyor musunuz?
        </p>
      </Dialog>
    </div>
  );
}

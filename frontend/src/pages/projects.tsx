import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { FolderKanban, Plus, Users } from "lucide-react";
import { PageHeader } from "../components/page-header";
import { RoleBadge } from "../components/badges";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { Dialog } from "../components/ui/dialog";
import { Field, Input, Textarea } from "../components/ui/form";
import { EmptyState, Skeleton } from "../components/ui/misc";
import { api } from "../lib/api";
import { queryKeys } from "../lib/query";
import { clampPercent, cn, errorMessage } from "../lib/utils";

const schema = z.object({
  key: z
    .string()
    .min(2, "En az 2 karakter")
    .max(10, "En fazla 10 karakter")
    .regex(/^[A-Za-z0-9_-]+$/, "Yalnızca harf, rakam, tire ve alt çizgi"),
  name: z.string().min(2, "En az 2 karakter").max(120),
  description: z.string().max(2000).optional(),
});

type ProjectValues = z.infer<typeof schema>;

function CreateProjectDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProjectValues>({ resolver: zodResolver(schema) });

  const mutation = useMutation({
    mutationFn: (values: ProjectValues) =>
      api.projects.create({
        key: values.key.toUpperCase(),
        name: values.name,
        description: values.description ?? "",
      }),
    onSuccess: (project) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.setQueryData(queryKeys.project(project.id), project);
      toast.success(`"${project.name}" projesi oluşturuldu`);
      reset();
      onClose();
      navigate(`/projects/${project.id}`);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Yeni proje"
      description="Proje anahtarı görev numaralandırmasında ve kısayollarda kullanılır."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
          <Button
            loading={mutation.isPending}
            onClick={handleSubmit((values) => mutation.mutate(values))}
          >
            Projeyi oluştur
          </Button>
        </>
      }
    >
      <form className="space-y-4" onSubmit={handleSubmit((values) => mutation.mutate(values))}>
        <Field
          label="Proje anahtarı"
          htmlFor="key"
          hint="Örn. DEVT, MOB, API"
          error={errors.key?.message}
        >
          <Input
            id="key"
            placeholder="DEVT"
            className="uppercase"
            maxLength={10}
            {...register("key")}
          />
        </Field>

        <Field label="Proje adı" htmlFor="name" error={errors.name?.message}>
          <Input id="name" placeholder="DevTrack Platform" {...register("name")} />
        </Field>

        <Field label="Açıklama" htmlFor="description" error={errors.description?.message}>
          <Textarea
            id="description"
            placeholder="Projenin kapsamı, hedefleri..."
            rows={3}
            {...register("description")}
          />
        </Field>
      </form>
    </Dialog>
  );
}

export function ProjectsPage() {
  const [dialogOpen, setDialogOpen] = useState(false);
  const { data, isLoading } = useQuery({
    queryKey: queryKeys.projects,
    queryFn: () => api.projects.list(),
  });

  return (
    <>
      <PageHeader
        title="Projeler"
        description="Erişiminiz olan tüm projeler ve güncel ilerlemeleri."
        actions={
          <Button onClick={() => setDialogOpen(true)} icon={<Plus className="h-4 w-4" />}>
            Yeni proje
          </Button>
        }
      />

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-44" />
          ))}
        </div>
      ) : !data || data.length === 0 ? (
        <Card>
          <EmptyState
            icon={<FolderKanban className="h-5 w-5" />}
            title="Henüz proje yok"
            description="İlk projenizi oluşturarak görev panosu, ekip ve servis izlemeyi kullanmaya başlayın."
            action={
              <Button onClick={() => setDialogOpen(true)} icon={<Plus className="h-4 w-4" />}>
                Proje oluştur
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((project) => {
            const percent = project.task_count
              ? clampPercent((project.done_count / project.task_count) * 100)
              : 0;

            return (
              <Link key={project.id} to={`/projects/${project.id}`} className="group block">
                <Card className="flex h-full flex-col p-5 transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-indigo-200 group-hover:shadow-md group-hover:shadow-indigo-100/60">
                  <div className="flex items-start justify-between gap-3">
                    <span className="rounded-md bg-slate-100 px-2 py-1 font-mono text-[11px] font-semibold tracking-wide text-slate-600">
                      {project.key}
                    </span>
                    {project.my_role ? <RoleBadge role={project.my_role} /> : null}
                  </div>

                  <h3 className="mt-3 text-sm font-semibold text-slate-900 group-hover:text-indigo-700">
                    {project.name}
                  </h3>
                  <p className="mt-1 line-clamp-2 min-h-[2.5rem] text-xs leading-relaxed text-slate-500">
                    {project.description || "Açıklama eklenmedi."}
                  </p>

                  <div className="mt-auto pt-4">
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span>İlerleme</span>
                      <span className="font-medium text-slate-700">
                        {project.done_count}/{project.task_count} · %{percent}
                      </span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={cn(
                          "h-full rounded-full transition-all",
                          percent === 100 ? "bg-emerald-500" : "bg-indigo-500",
                        )}
                        style={{ width: `${percent}%` }}
                      />
                    </div>

                    <div className="mt-3 flex items-center gap-3 text-[11px] text-slate-400">
                      <span className="flex items-center gap-1">
                        <Users className="h-3.5 w-3.5" />
                        {project.member_count} üye
                      </span>
                      <span className="flex items-center gap-1">
                        <FolderKanban className="h-3.5 w-3.5" />
                        {project.task_count} görev
                      </span>
                    </div>
                  </div>
                </Card>
              </Link>
            );
          })}
        </div>
      )}

      <CreateProjectDialog open={dialogOpen} onClose={() => setDialogOpen(false)} />
    </>
  );
}

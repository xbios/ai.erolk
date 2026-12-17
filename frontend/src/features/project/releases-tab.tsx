import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { format } from "date-fns";
import {
  CalendarDays,
  GitCommitHorizontal,
  Pencil,
  Plus,
  Rocket,
  Siren,
  Trash2,
  Undo2,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Dialog } from "../../components/ui/dialog";
import { Field, Input, Select, Textarea } from "../../components/ui/form";
import { Badge, EmptyState, Skeleton } from "../../components/ui/misc";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { Release, ReleaseEnvironment, ReleaseStatus } from "../../lib/types";
import {
  RELEASE_ENV_META,
  RELEASE_STATUS_META,
  cn,
  errorMessage,
  formatDateTime,
  parseApiDate,
  taskCode,
} from "../../lib/utils";

const ENVIRONMENTS: ReleaseEnvironment[] = ["development", "staging", "production", "other"];
const STATUSES: ReleaseStatus[] = ["planned", "deployed", "failed", "rolled_back"];

function toLocalInput(value: string | null): string {
  const date = parseApiDate(value);
  return date ? format(date, "yyyy-MM-dd'T'HH:mm") : "";
}

export function ReleasesTab({
  projectId,
  projectKey,
  canWrite,
  onOpenTask,
}: {
  projectId: number;
  projectKey: string;
  canWrite: boolean;
  onOpenTask?: (taskId: number) => void;
}) {
  const queryClient = useQueryClient();
  const [editor, setEditor] = useState<{ open: boolean; release: Release | null }>({
    open: false,
    release: null,
  });
  const [confirmDelete, setConfirmDelete] = useState<Release | null>(null);
  const [version, setVersion] = useState("");
  const [environment, setEnvironment] = useState<ReleaseEnvironment>("production");
  const [status, setStatus] = useState<ReleaseStatus>("planned");
  const [commitRef, setCommitRef] = useState("");
  const [notes, setNotes] = useState("");
  const [deployedAt, setDeployedAt] = useState("");

  const { data: releases = [], isLoading } = useQuery({
    queryKey: queryKeys.releases(projectId),
    queryFn: () => api.releases.list(projectId),
  });

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.releases(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["activity", projectId] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  function openEditor(release: Release | null) {
    setEditor({ open: true, release });
    setVersion(release?.version ?? "");
    setEnvironment(release?.environment ?? "production");
    setStatus(release?.status ?? "planned");
    setCommitRef(release?.commit_ref ?? "");
    setNotes(release?.notes ?? "");
    setDeployedAt(toLocalInput(release?.deployed_at ?? null));
  }

  const save = useMutation({
    mutationFn: () => {
      const input = {
        version: version.trim(),
        environment,
        status,
        commit_ref: commitRef.trim() || null,
        notes: notes.trim(),
        deployed_at: deployedAt ? new Date(deployedAt).toISOString() : null,
      };
      return editor.release
        ? api.releases.update(projectId, editor.release.id, input)
        : api.releases.create(projectId, input);
    },
    onSuccess: () => {
      toast.success(editor.release ? "Sürüm güncellendi" : "Sürüm kaydedildi");
      setEditor({ open: false, release: null });
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const clearCandidate = useMutation({
    mutationFn: (release: Release) =>
      api.releases.update(projectId, release.id, { rollback_candidate: false }),
    onSuccess: () => {
      invalidate();
      toast.success("Geri alma adaylığı kaldırıldı");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: (releaseId: number) => api.releases.remove(projectId, releaseId),
    onSuccess: () => {
      toast.success("Sürüm kaydı silindi");
      setConfirmDelete(null);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-500">
          {releases.length > 0
            ? `${releases.length} sürüm kaydı · en yeniden eskiye`
            : "Hangi sürümün nerede olduğunu kayıt altına alın"}
        </p>
        {canWrite ? (
          <Button size="sm" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => openEditor(null)}>
            Yeni sürüm
          </Button>
        ) : null}
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-20" />
          ))}
        </div>
      ) : releases.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Rocket className="h-5 w-5" />}
            title="Sürüm kaydı yok"
            description="Staging ve production'a çıkan sürümleri tarih, commit ve notlarıyla kaydedin."
            action={
              canWrite ? (
                <Button onClick={() => openEditor(null)} icon={<Plus className="h-4 w-4" />}>
                  İlk sürümü kaydet
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <Card className="divide-y divide-slate-100">
          {releases.map((release) => {
            const env = RELEASE_ENV_META[release.environment];
            const statusMeta = RELEASE_STATUS_META[release.status];
            return (
              <div
                key={release.id}
                className="flex flex-wrap items-start gap-3 px-4 py-3.5 sm:flex-nowrap"
              >
                <span
                  className={cn(
                    "mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
                    release.environment === "production"
                      ? "bg-emerald-50 text-emerald-600"
                      : release.environment === "staging"
                        ? "bg-amber-50 text-amber-600"
                        : "bg-slate-100 text-slate-500",
                  )}
                >
                  <Rocket className="h-4 w-4" />
                </span>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-sm font-semibold text-slate-900">
                      {release.version}
                    </span>
                    <Badge className={env.badge}>{env.label}</Badge>
                    <Badge className={statusMeta.badge}>{statusMeta.label}</Badge>
                    {release.rollback_candidate ? (
                      <Badge className="bg-rose-50 text-rose-700 ring-rose-200">
                        <Undo2 className="h-3 w-3" />
                        Geri alma adayı
                      </Badge>
                    ) : null}
                  </div>

                  {release.incidents.length > 0 ? (
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                      <span className="text-slate-500">
                        Deploy'dan kısa süre sonra düşen servisler:
                      </span>
                      {release.incidents.map((incident) => (
                        <button
                          key={incident.id}
                          type="button"
                          onClick={() => onOpenTask?.(incident.id)}
                          title={incident.title}
                          className="inline-flex items-center gap-1 rounded bg-rose-50 px-1.5 py-0.5 font-mono font-medium text-rose-700 ring-1 ring-inset ring-rose-200 hover:bg-rose-100"
                        >
                          <Siren className="h-3 w-3" />
                          {taskCode(projectKey, incident.number)}
                        </button>
                      ))}
                    </div>
                  ) : null}

                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-500">
                    {release.notes || "Not eklenmedi."}
                  </p>

                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-400">
                    <span className="flex items-center gap-1">
                      <CalendarDays className="h-3.5 w-3.5" />
                      {release.deployed_at
                        ? formatDateTime(release.deployed_at)
                        : "Henüz yayınlanmadı"}
                    </span>
                    {release.commit_ref ? (
                      <span className="flex items-center gap-1 font-mono">
                        <GitCommitHorizontal className="h-3.5 w-3.5" />
                        {release.commit_ref}
                      </span>
                    ) : null}
                    <span className="truncate">
                      {release.created_by?.full_name ?? "Bilinmeyen"}
                    </span>
                  </div>
                </div>

                {canWrite ? (
                  <div className="flex shrink-0 items-center gap-1">
                    {release.rollback_candidate ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={clearCandidate.isPending}
                        onClick={() => clearCandidate.mutate(release)}
                        title="Sürüm sorumlu değilse adaylığı kaldırın; geri alınca kendiliğinden kalkar"
                      >
                        Adaylıktan çıkar
                      </Button>
                    ) : null}
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      aria-label="Düzenle"
                      title="Düzenle"
                      onClick={() => openEditor(release)}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="icon-sm"
                      variant="ghost"
                      aria-label="Sil"
                      title="Sil"
                      onClick={() => setConfirmDelete(release)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                ) : null}
              </div>
            );
          })}
        </Card>
      )}

      <Dialog
        open={editor.open}
        onClose={() => setEditor({ open: false, release: null })}
        title={editor.release ? "Sürümü düzenle" : "Yeni sürüm"}
        description="Sürüm etiketi, ortam ve yayın zamanı."
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditor({ open: false, release: null })}>
              Vazgeç
            </Button>
            <Button loading={save.isPending} disabled={!version.trim()} onClick={() => save.mutate()}>
              Kaydet
            </Button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Sürüm" htmlFor="release-version" hint="Örn. v1.4.0 veya 2026.11.1">
            <Input
              id="release-version"
              value={version}
              maxLength={40}
              placeholder="v1.0.0"
              onChange={(event) => setVersion(event.target.value)}
            />
          </Field>

          <Field label="Ortam" htmlFor="release-environment">
            <Select
              id="release-environment"
              value={environment}
              onChange={(event) => setEnvironment(event.target.value as ReleaseEnvironment)}
            >
              {ENVIRONMENTS.map((item) => (
                <option key={item} value={item}>
                  {RELEASE_ENV_META[item].label}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Durum" htmlFor="release-status">
            <Select
              id="release-status"
              value={status}
              onChange={(event) => setStatus(event.target.value as ReleaseStatus)}
            >
              {STATUSES.map((item) => (
                <option key={item} value={item}>
                  {RELEASE_STATUS_META[item].label}
                </option>
              ))}
            </Select>
          </Field>

          <Field
            label="Yayın zamanı"
            htmlFor="release-deployed"
            hint="Boş bırakılırsa 'Yayında' durumunda şimdi kullanılır."
          >
            <Input
              id="release-deployed"
              type="datetime-local"
              value={deployedAt}
              onChange={(event) => setDeployedAt(event.target.value)}
            />
          </Field>

          <Field label="Commit / tag" htmlFor="release-commit" className="sm:col-span-2">
            <Input
              id="release-commit"
              value={commitRef}
              maxLength={100}
              placeholder="a1b2c3d veya v1.0.0"
              onChange={(event) => setCommitRef(event.target.value)}
            />
          </Field>

          <Field label="Notlar" htmlFor="release-notes" className="sm:col-span-2">
            <Textarea
              id="release-notes"
              value={notes}
              rows={4}
              maxLength={4000}
              placeholder="Bu sürümde neler değişti?"
              onChange={(event) => setNotes(event.target.value)}
            />
          </Field>
        </div>
      </Dialog>

      <Dialog
        open={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title="Sürüm kaydını sil"
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmDelete(null)}>
              Vazgeç
            </Button>
            <Button
              variant="danger"
              loading={remove.isPending}
              onClick={() => confirmDelete && remove.mutate(confirmDelete.id)}
            >
              Sil
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          <span className="font-medium text-slate-900">{confirmDelete?.version}</span> sürüm kaydı
          kalıcı olarak silinecek.
        </p>
      </Dialog>
    </div>
  );
}

import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  BookOpen,
  ExternalLink,
  FolderGit2,
  FolderOpen,
  GitBranch,
  Link2,
  Palette,
  Pencil,
  Plus,
  Rocket,
  Trash2,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card, CardContent, CardHeader } from "../../components/ui/card";
import { Dialog } from "../../components/ui/dialog";
import { Field, Input, Select } from "../../components/ui/form";
import { EmptyState, Skeleton } from "../../components/ui/misc";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { LinkKind, ProjectLink } from "../../lib/types";
import { LINK_KIND_META, cn, errorMessage, formatRelative } from "../../lib/utils";

const KIND_ICON: Record<LinkKind, React.ElementType> = {
  repo: FolderGit2,
  local: FolderOpen,
  deploy: Rocket,
  docs: BookOpen,
  design: Palette,
  ci: GitBranch,
  other: Link2,
};

const KIND_TONE: Record<LinkKind, string> = {
  repo: "bg-slate-100 text-slate-600",
  local: "bg-sky-50 text-sky-700",
  deploy: "bg-emerald-50 text-emerald-600",
  docs: "bg-indigo-50 text-indigo-600",
  design: "bg-violet-50 text-violet-600",
  ci: "bg-amber-50 text-amber-700",
  other: "bg-slate-100 text-slate-500",
};

function hostOf(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

function localFolderName(url: string): string {
  try {
    return decodeURIComponent(url.slice("local-folder://".length));
  } catch {
    return url;
  }
}

type DirectoryPickerWindow = Window & {
  showDirectoryPicker?: () => Promise<{ name: string }>;
};

export function LinksCard({
  projectId,
  canEdit,
}: {
  projectId: number;
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const directoryInput = useRef<HTMLInputElement>(null);
  const [editor, setEditor] = useState<{ open: boolean; link: ProjectLink | null }>({
    open: false,
    link: null,
  });
  const [confirmDelete, setConfirmDelete] = useState<ProjectLink | null>(null);
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [folderName, setFolderName] = useState("");
  const [kind, setKind] = useState<LinkKind>("repo");

  const { data: links = [], isLoading } = useQuery({
    queryKey: queryKeys.links(projectId),
    queryFn: () => api.links.list(projectId),
  });

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.links(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["activity", projectId] });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  function openEditor(link: ProjectLink | null) {
    setEditor({ open: true, link });
    setLabel(link?.label ?? "");
    setUrl(link?.url ?? "");
    setKind(link?.kind ?? "repo");
    setFolderName(link?.kind === "local" ? localFolderName(link.url) : "");
  }

  function setSelectedFolder(name: string) {
    setFolderName(name);
    setUrl(`local-folder://${encodeURIComponent(name)}`);
    setLabel((current) => current.trim() ? current : name);
  }

  async function chooseLocalFolder() {
    const picker = (window as DirectoryPickerWindow).showDirectoryPicker;
    if (!picker) {
      directoryInput.current?.click();
      return;
    }

    try {
      const directory = await picker.call(window);
      setSelectedFolder(directory.name);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      toast.error("Yerel klasör seçilemedi.");
    }
  }

  const save = useMutation({
    mutationFn: () => {
      const input = { label: label.trim(), url: url.trim(), kind };
      return editor.link
        ? api.links.update(projectId, editor.link.id, input)
        : api.links.create(projectId, input);
    },
    onSuccess: () => {
      toast.success(editor.link ? "Bağlantı güncellendi" : "Bağlantı eklendi");
      setEditor({ open: false, link: null });
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const remove = useMutation({
    mutationFn: (linkId: number) => api.links.remove(projectId, linkId),
    onSuccess: () => {
      toast.success("Bağlantı kaldırıldı");
      setConfirmDelete(null);
      invalidate();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const valid =
    label.trim().length > 0 &&
    (kind === "local" ? folderName.length > 0 : /^https?:\/\/\S+$/.test(url.trim()));

  return (
    <>
      <Card>
        <CardHeader
          title="Bağlantılar"
          description="Depo, ortam ve dokümanlara hızlı erişim."
          action={
            canEdit ? (
              <Button
                size="sm"
                variant="secondary"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => openEditor(null)}
              >
                Ekle
              </Button>
            ) : null
          }
        />
        <CardContent className="pt-3">
          {isLoading ? (
            <div className="space-y-2">
              {[0, 1, 2].map((index) => (
                <Skeleton key={index} className="h-10" />
              ))}
            </div>
          ) : links.length === 0 ? (
            <EmptyState
              icon={<Link2 className="h-5 w-5" />}
              title="Bağlantı yok"
              description="Depo, staging ve doküman adreslerini ekleyin; her sekmeden tek tıkla açılsın."
              className="py-6"
              action={
                canEdit ? (
                  <Button
                    size="sm"
                    onClick={() => openEditor(null)}
                    icon={<Plus className="h-3.5 w-3.5" />}
                  >
                    Bağlantı ekle
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <ul className="-mx-2 space-y-0.5">
              {links.map((link) => {
                const Icon = KIND_ICON[link.kind] ?? Link2;
                const details =
                  link.kind === "local" ? `Yerel klasör · ${localFolderName(link.url)}` : hostOf(link.url);
                return (
                  <li
                    key={link.id}
                    className="group flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors hover:bg-slate-50"
                  >
                    <span
                      className={cn(
                        "flex h-7 w-7 shrink-0 items-center justify-center rounded-md",
                        KIND_TONE[link.kind] ?? KIND_TONE.other,
                      )}
                      title={LINK_KIND_META[link.kind]}
                    >
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    {link.kind === "local" ? (
                      <div className="min-w-0 flex-1" title={details}>
                        <span className="block truncate text-[13px] font-medium text-slate-800">
                          {link.label}
                        </span>
                        <span className="block truncate text-[11px] text-slate-400">{details}</span>
                      </div>
                    ) : (
                      <a
                        href={link.url}
                        target="_blank"
                        rel="noreferrer"
                        className="min-w-0 flex-1"
                        title={link.url}
                      >
                        <span className="block truncate text-[13px] font-medium text-slate-800 group-hover:text-indigo-600">
                          {link.label}
                        </span>
                        <span className="block truncate text-[11px] text-slate-400">
                          {details}
                        </span>
                      </a>
                    )}
                    {link.kind !== "local" ? (
                      <ExternalLink className="hidden h-3.5 w-3.5 shrink-0 text-slate-300 group-hover:block" />
                    ) : null}
                    {canEdit ? (
                      <span className="hidden shrink-0 items-center gap-0.5 group-hover:flex">
                        <button
                          type="button"
                          onClick={() => openEditor(link)}
                          className="rounded p-1 text-slate-400 transition-colors hover:bg-white hover:text-indigo-600"
                          title="Düzenle"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDelete(link)}
                          className="rounded p-1 text-slate-400 transition-colors hover:bg-white hover:text-rose-600"
                          title="Kaldır"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </span>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}

          {links.length > 0 ? (
            <p className="mt-2 text-[11px] text-slate-400">
              {links.length} bağlantı · son eklenen {formatRelative(links[links.length - 1].created_at)}
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Dialog
        open={editor.open}
        onClose={() => setEditor({ open: false, link: null })}
        title={editor.link ? "Bağlantıyı düzenle" : "Bağlantı ekle"}
        description="GitHub deposu, yerel klasör, yayın ortamı veya doküman bağlantısı ekleyin."
        size="sm"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditor({ open: false, link: null })}>
              Vazgeç
            </Button>
            <Button loading={save.isPending} disabled={!valid} onClick={() => save.mutate()}>
              Kaydet
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Tür" htmlFor="link-kind">
            <Select
              id="link-kind"
              value={kind}
              onChange={(event) => {
                setKind(event.target.value as LinkKind);
                setUrl("");
                setFolderName("");
              }}
            >
              {(Object.keys(LINK_KIND_META) as LinkKind[]).map((item) => (
                <option key={item} value={item}>
                  {LINK_KIND_META[item]}
                </option>
              ))}
            </Select>
          </Field>

          <Field label="Etiket" htmlFor="link-label">
            <Input
              id="link-label"
              value={label}
              maxLength={60}
              placeholder="Örn. Depo (GitHub)"
              onChange={(event) => setLabel(event.target.value)}
            />
          </Field>

          {kind === "local" ? (
            <Field
              label="Yerel klasör"
              htmlFor="link-folder"
              hint="Tarayıcı güvenliği nedeniyle klasörün adı kaydedilir; bilgisayarınızdaki dosya yolu paylaşılmaz."
            >
              <div className="flex items-center gap-2">
                <Button
                  id="link-folder"
                  type="button"
                  variant="secondary"
                  icon={<FolderOpen className="h-4 w-4" />}
                  onClick={() => void chooseLocalFolder()}
                >
                  Klasör seç
                </Button>
                <span className="truncate text-sm text-slate-600">
                  {folderName || "Henüz klasör seçilmedi"}
                </span>
              </div>
              <input
                ref={(input) => {
                  directoryInput.current = input;
                  input?.setAttribute("webkitdirectory", "");
                }}
                type="file"
                hidden
                multiple
                onChange={(event) => {
                  const relativePath = event.currentTarget.files?.[0]?.webkitRelativePath;
                  if (relativePath) setSelectedFolder(relativePath.split("/")[0]);
                  event.currentTarget.value = "";
                }}
              />
            </Field>
          ) : (
            <>
              <Field label="Adres" htmlFor="link-url" hint="http:// veya https:// ile başlamalı">
                <Input
                  id="link-url"
                  value={url}
                  maxLength={500}
                  placeholder="https://github.com/kullanici/proje"
                  onChange={(event) => setUrl(event.target.value)}
                />
              </Field>

              {url.trim() && !/^https?:\/\/\S+$/.test(url.trim()) ? (
                <p className="text-xs font-medium text-rose-600">
                  Geçerli bir http(s) adresi girin.
                </p>
              ) : null}
            </>
          )}
        </div>
      </Dialog>

      <Dialog
        open={confirmDelete !== null}
        onClose={() => setConfirmDelete(null)}
        title="Bağlantıyı kaldır"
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
              Kaldır
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          <span className="font-medium text-slate-900">{confirmDelete?.label}</span> bağlantısı
          projeden kaldırılacak.
        </p>
      </Dialog>
    </>
  );
}

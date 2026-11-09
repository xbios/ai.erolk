import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Plus, UserMinus } from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Dialog } from "../../components/ui/dialog";
import { Field, Input, Select } from "../../components/ui/form";
import { Avatar, Skeleton } from "../../components/ui/misc";
import { RoleBadge } from "../../components/badges";
import { api } from "../../lib/api";
import { queryKeys } from "../../lib/query";
import type { Project, Role } from "../../lib/types";
import { ROLE_META, errorMessage, formatRelative } from "../../lib/utils";

const ROLES: Role[] = ["admin", "member", "viewer"];

const schema = z.object({
  email: z.string().email("Geçerli bir e-posta girin"),
  role: z.enum(["admin", "member", "viewer"]),
});

type AddMemberValues = z.infer<typeof schema>;

export function TeamTab({ project, canManage }: { project: Project; canManage: boolean }) {
  const queryClient = useQueryClient();
  const [dialogOpen, setDialogOpen] = useState(false);

  const { data: members = [], isLoading } = useQuery({
    queryKey: queryKeys.members(project.id),
    queryFn: () => api.members.list(project.id),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<AddMemberValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", role: "member" },
  });

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: queryKeys.members(project.id) });
    void queryClient.invalidateQueries({ queryKey: queryKeys.project(project.id) });
    void queryClient.invalidateQueries({ queryKey: ["projects"] });
    void queryClient.invalidateQueries({ queryKey: ["activity", project.id] });
  }

  const addMember = useMutation({
    mutationFn: (values: AddMemberValues) => api.members.add(project.id, values),
    onSuccess: (member) => {
      invalidate();
      toast.success(`${member.user.full_name} ekibe eklendi`);
      reset();
      setDialogOpen(false);
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const changeRole = useMutation({
    mutationFn: ({ userId, role }: { userId: number; role: Role }) =>
      api.members.updateRole(project.id, userId, role),
    onSuccess: () => {
      invalidate();
      toast.success("Rol güncellendi");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  const removeMember = useMutation({
    mutationFn: (userId: number) => api.members.remove(project.id, userId),
    onSuccess: () => {
      invalidate();
      toast.success("Üye çıkarıldı");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <p className="text-xs text-slate-500">{members.length} kişi bu projede</p>
        {canManage ? (
          <Button size="sm" onClick={() => setDialogOpen(true)} icon={<Plus className="h-3.5 w-3.5" />}>
            Üye ekle
          </Button>
        ) : null}
      </div>

      <Card className="divide-y divide-slate-100">
        {isLoading ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2].map((index) => (
              <Skeleton key={index} className="h-12" />
            ))}
          </div>
        ) : (
          members.map((member) => {
            const isOwner = member.role === "owner";
            return (
              <div key={member.user.id} className="flex items-center gap-3 px-4 py-3">
                <Avatar name={member.user.full_name} size="md" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[13px] font-medium text-slate-800">
                    {member.user.full_name}
                  </p>
                  <p className="truncate text-[11px] text-slate-400">{member.user.email}</p>
                </div>

                <span className="hidden text-[11px] text-slate-400 sm:block">
                  {formatRelative(member.created_at)}
                </span>

                {canManage && !isOwner ? (
                  <Select
                    value={member.role}
                    className="h-8 w-32 text-xs"
                    disabled={changeRole.isPending}
                    onChange={(event) =>
                      changeRole.mutate({
                        userId: member.user.id,
                        role: event.target.value as Role,
                      })
                    }
                  >
                    {ROLES.map((role) => (
                      <option key={role} value={role}>
                        {ROLE_META[role]}
                      </option>
                    ))}
                  </Select>
                ) : (
                  <RoleBadge role={member.role} />
                )}

                {canManage && !isOwner ? (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    title="Üyeyi çıkar"
                    onClick={() => removeMember.mutate(member.user.id)}
                  >
                    <UserMinus className="h-4 w-4" />
                  </Button>
                ) : null}
              </div>
            );
          })
        )}
      </Card>

      {!canManage ? (
        <p className="mt-3 text-[11px] text-slate-400">
          Üye eklemek veya rol değiştirmek için yönetici yetkisi gerekir.
        </p>
      ) : null}

      <Dialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        title="Ekibe üye ekle"
        description="Kullanıcının önceden bir DevTrack hesabı olmalı."
        footer={
          <>
            <Button variant="secondary" onClick={() => setDialogOpen(false)}>
              Vazgeç
            </Button>
            <Button
              loading={addMember.isPending}
              onClick={handleSubmit((values) => addMember.mutate(values))}
            >
              Ekle
            </Button>
          </>
        }
      >
        <form className="space-y-4" onSubmit={handleSubmit((values) => addMember.mutate(values))}>
          <Field label="E-posta" htmlFor="member-email" error={errors.email?.message}>
            <Input
              id="member-email"
              type="email"
              placeholder="kisi@sirket.com"
              {...register("email")}
            />
          </Field>

          <Field label="Rol" htmlFor="member-role">
            <Select id="member-role" {...register("role")}>
              {ROLES.map((role) => (
                <option key={role} value={role}>
                  {ROLE_META[role]}
                </option>
              ))}
            </Select>
          </Field>
        </form>
      </Dialog>
    </div>
  );
}

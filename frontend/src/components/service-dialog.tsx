import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { Dialog } from "./ui/dialog";
import { Button } from "./ui/button";
import { Field, Input, Select } from "./ui/form";
import { api } from "../lib/api";
import { errorMessage } from "../lib/utils";

const schema = z.object({
  name: z.string().min(2, "En az 2 karakter").max(120),
  url: z
    .string()
    .min(4, "Adres gerekli")
    .refine((value) => /^https?:\/\//i.test(value), "http:// veya https:// ile başlamalı"),
  method: z.string(),
  expected_status: z.coerce.number().min(100, "100-599 arası").max(599, "100-599 arası"),
  interval_seconds: z.coerce.number().min(30, "En az 30 saniye").max(86400),
});

type ServiceValues = z.infer<typeof schema>;

export function ServiceDialog({
  open,
  onClose,
  projectId,
}: {
  open: boolean;
  onClose: () => void;
  projectId: number;
}) {
  const queryClient = useQueryClient();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ServiceValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: "",
      url: "https://",
      method: "GET",
      expected_status: 200,
      interval_seconds: 300,
    },
  });

  const mutation = useMutation({
    mutationFn: (values: ServiceValues) =>
      api.services.create(projectId, {
        name: values.name,
        url: values.url,
        method: values.method,
        expected_status: values.expected_status,
        interval_seconds: values.interval_seconds,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["services"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success("Servis izlemeye alındı");
      reset();
      onClose();
    },
    onError: (error) => toast.error(errorMessage(error)),
  });

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Servis ekle"
      description="Uç nokta, aralık ve beklenen durum kodu ile sağlık kontrolü tanımlayın."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
          <Button
            loading={mutation.isPending}
            onClick={handleSubmit((values) => mutation.mutate(values))}
          >
            İzlemeye al
          </Button>
        </>
      }
    >
      <form className="space-y-4" onSubmit={handleSubmit((values) => mutation.mutate(values))}>
        <Field label="Servis adı" htmlFor="service-name" error={errors.name?.message}>
          <Input id="service-name" placeholder="Genel API" {...register("name")} />
        </Field>

        <Field label="Adres" htmlFor="service-url" error={errors.url?.message}>
          <Input id="service-url" placeholder="https://api.ornek.com/health" {...register("url")} />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Metot" htmlFor="service-method">
            <Select id="service-method" {...register("method")}>
              <option value="GET">GET</option>
              <option value="HEAD">HEAD</option>
              <option value="POST">POST</option>
            </Select>
          </Field>

          <Field
            label="Beklenen durum kodu"
            htmlFor="service-expected"
            error={errors.expected_status?.message}
          >
            <Input id="service-expected" type="number" min={100} max={599} {...register("expected_status")} />
          </Field>

          <Field
            label="Kontrol aralığı"
            htmlFor="service-interval"
            error={errors.interval_seconds?.message}
            className="sm:col-span-2"
          >
            <Select id="service-interval" {...register("interval_seconds")}>
              <option value={60}>Her 1 dakika</option>
              <option value={300}>Her 5 dakika</option>
              <option value={900}>Her 15 dakika</option>
              <option value={3600}>Her 1 saat</option>
            </Select>
          </Field>
        </div>
      </form>
    </Dialog>
  );
}

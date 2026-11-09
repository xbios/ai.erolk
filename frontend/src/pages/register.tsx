import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { toast } from "sonner";
import { ArrowRight } from "lucide-react";
import { useAuth } from "../lib/auth";
import { errorMessage } from "../lib/utils";
import { Button } from "../components/ui/button";
import { Field, Input } from "../components/ui/form";
import { AuthLayout } from "./auth-layout";

const schema = z.object({
  full_name: z.string().min(2, "Ad soyad en az 2 karakter olmalı").max(120),
  email: z.string().min(1, "E-posta gerekli").email("Geçerli bir e-posta adresi girin"),
  password: z.string().min(8, "Parola en az 8 karakter olmalı").max(128),
});

type RegisterValues = z.infer<typeof schema>;

export function RegisterPage() {
  const { user, register: registerUser } = useAuth();
  const navigate = useNavigate();
  const [submitting, setSubmitting] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RegisterValues>({ resolver: zodResolver(schema) });

  if (user) return <Navigate to="/dashboard" replace />;

  async function onSubmit(values: RegisterValues) {
    setSubmitting(true);
    try {
      await registerUser(values);
      toast.success("Hesabınız oluşturuldu");
      navigate("/dashboard", { replace: true });
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Hesap oluşturun"
      subtitle="İlk projenizi birkaç dakikada kurun."
      footer={
        <>
          Zaten hesabınız var mı?{" "}
          <Link to="/login" className="font-medium text-indigo-600 hover:text-indigo-700">
            Giriş yapın
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <Field label="Ad soyad" htmlFor="full_name" error={errors.full_name?.message}>
          <Input id="full_name" autoComplete="name" placeholder="Adınız Soyadınız" {...register("full_name")} />
        </Field>

        <Field label="E-posta" htmlFor="email" error={errors.email?.message}>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="ornek@sirket.com"
            {...register("email")}
          />
        </Field>

        <Field
          label="Parola"
          htmlFor="password"
          error={errors.password?.message}
          hint="En az 8 karakter."
        >
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            placeholder="••••••••"
            {...register("password")}
          />
        </Field>

        <Button type="submit" className="w-full" loading={submitting} icon={<ArrowRight className="h-4 w-4" />}>
          Hesabı oluştur
        </Button>
      </form>
    </AuthLayout>
  );
}

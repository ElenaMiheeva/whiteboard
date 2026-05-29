import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { useLogin } from "@/api/queries";
import { unwrapError } from "@/api/client";
import { useAuthStore } from "@/store/auth";
import { ErrorState } from "@/components/ErrorState";

interface FormValues {
  email: string;
  password: string;
}

export default function Login(): JSX.Element {
  const isAuth = useAuthStore((s) => Boolean(s.access_token));
  const location = useLocation();
  const navigate = useNavigate();
  const login = useLogin();
  const [serverError, setServerError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<FormValues>();

  if (isAuth) {
    const from = (location.state as { from?: string } | null)?.from ?? "/";
    return <Navigate to={from} replace />;
  }

  const onSubmit = handleSubmit(async (values) => {
    setServerError(null);
    try {
      await login.mutateAsync(values);
      navigate("/");
    } catch (err) {
      setServerError(await unwrapError(err));
    }
  });

  return (
    <div className="mx-auto mt-24 max-w-sm">
      <h1 className="mb-6 text-2xl font-semibold">Вход</h1>
      <form onSubmit={onSubmit} className="card space-y-4" noValidate>
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            className="input"
            {...register("email", { required: true })}
          />
        </div>
        <div>
          <label className="label" htmlFor="password">Пароль</label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            className="input"
            {...register("password", { required: true })}
          />
        </div>
        {serverError && <ErrorState message={serverError} />}
        <button type="submit" className="btn-primary w-full" disabled={formState.isSubmitting}>
          Войти
        </button>
        <p className="text-center text-xs text-muted">
          Нет аккаунта?{" "}
          <Link to="/register" className="text-accent hover:underline">
            Зарегистрироваться
          </Link>
        </p>
      </form>
    </div>
  );
}

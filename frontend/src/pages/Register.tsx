import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button, Card, ErrorNotice, Field, Input } from "../components/ui";
import { ApiError } from "../api/client";
import { errorMessage } from "../lib/errors";
import { safeNext } from "./Login";

export default function Register() {
  const { t } = useTranslation();
  const { user, register } = useAuth();
  const [params] = useSearchParams();
  // One redirect target for both "already logged in" and "just registered", so the two cannot race.
  const after = params.get("next") ? safeNext(params.get("next")) : "/communities";
  const [form, setForm] = useState({ full_name: "", email: "", phone: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  if (user) return <Navigate to={after} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (form.password.length < 8) return setError(t("auth.passwordMin"));
    setBusy(true);
    setError("");
    try {
      await register({ full_name: form.full_name.trim(), email: form.email.trim(), password: form.password, phone: form.phone.trim() || undefined });
      // the <Navigate> above takes over as soon as the user is set
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? t("auth.emailTaken") : errorMessage(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <Card>
        <h1 className="mb-1 text-2xl font-bold">{t("nav.register")}</h1>
        <p className="mb-5 text-sm text-slate-600">{t("auth.registerSub")}</p>
        <form onSubmit={submit} className="space-y-4">
          <Field label={t("auth.fullName")}>{(id) => <Input id={id} autoComplete="name" required maxLength={120} value={form.full_name} onChange={set("full_name")} />}</Field>
          <Field label={t("auth.email")}>{(id) => <Input id={id} type="email" autoComplete="email" required value={form.email} onChange={set("email")} />}</Field>
          <Field label={t("auth.phone")}>{(id) => <Input id={id} type="tel" autoComplete="tel" maxLength={30} value={form.phone} onChange={set("phone")} />}</Field>
          <Field label={t("auth.password")} hint={t("auth.passwordMin")}>{(id) => <Input id={id} type="password" autoComplete="new-password" required minLength={8} value={form.password} onChange={set("password")} />}</Field>
          {error && <ErrorNotice message={error} />}
          <Button type="submit" loading={busy} className="w-full">{t("nav.register")}</Button>
        </form>
        <p className="mt-4 text-center text-sm text-slate-600">
          {t("auth.haveAccount")} <Link className="font-medium text-brand-800 hover:underline" to="/login">{t("nav.login")}</Link>
        </p>
      </Card>
    </div>
  );
}

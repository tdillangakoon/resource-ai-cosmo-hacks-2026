import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { LANGUAGES } from "../i18n";
import { useToast } from "../components/Toast";
import { Button, Card, Field, Input, PageHeader, Select } from "../components/ui";
import { errorMessage } from "../lib/errors";

export default function Profile() {
  const { t, i18n } = useTranslation();
  const { user, refreshUser, logout } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(user?.full_name ?? "");
  const [phone, setPhone] = useState(user?.phone ?? "");
  const [lang, setLang] = useState(user?.preferred_language ?? "en");
  const save = useMutation({
    mutationFn: () => api.auth.updateProfile({ full_name: name.trim(), phone: phone.trim() || null, preferred_language: lang }),
    onSuccess: async () => {
      localStorage.setItem("lang", lang);
      await i18n.changeLanguage(lang);
      await refreshUser();
      toast.push("success", t("profile.saved"));
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  if (!user) return null;
  return (
    <div className="mx-auto max-w-lg">
      <PageHeader title={t("nav.profile")} />
      <Card>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (name.trim()) save.mutate(); }}>
          <Field label={t("auth.email")}>{(id) => <Input id={id} value={user.email} disabled />}</Field>
          <Field label={t("auth.fullName")}>{(id) => <Input id={id} required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
          <Field label={t("auth.phone")} hint={t("profile.phoneHint")}>{(id) => <Input id={id} type="tel" maxLength={30} value={phone} onChange={(e) => setPhone(e.target.value)} />}</Field>
          <Field label={t("nav.language")}>{(id) => <Select id={id} value={lang} onChange={(e) => setLang(e.target.value)}>{LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}</Select>}</Field>
          <div className="flex gap-3"><Button type="submit" loading={save.isPending}>{t("common.save")}</Button><Button type="button" variant="secondary" onClick={logout}>{t("nav.logout")}</Button></div>
        </form>
      </Card>
    </div>
  );
}

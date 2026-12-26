import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { MapPicker } from "../components/MapPicker";
import { useToast } from "../components/Toast";
import { Button, Card, Field, Input, Notice, PageHeader, Select, Textarea } from "../components/ui";
import { errorMessage } from "../lib/errors";
import type { Coords } from "../lib/geo";

export default function CommunityNew() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const toast = useToast();
  const qc = useQueryClient();
  const [f, setF] = useState({ name: "", type: "area" as "area" | "university", region: "", description: "" });
  const [loc, setLoc] = useState<Coords | null>(null);
  const [err, setErr] = useState("");
  const create = useMutation({
    mutationFn: () => api.communities.create({ name: f.name.trim(), type: f.type, region: f.region.trim() || undefined, description: f.description.trim() || undefined, lat: loc?.lat, lng: loc?.lng }),
    onSuccess: (c) => { toast.push("success", t("community.created")); void qc.invalidateQueries({ queryKey: ["communities"] }); nav(`/communities/${c.id}`); },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title={t("community.create")} subtitle={t("community.createSub")} />
      <Card>
        <form className="space-y-4" noValidate onSubmit={(e) => { e.preventDefault(); if (f.name.trim().length < 3) return setErr(t("community.errName")); setErr(""); create.mutate(); }}>
          <Field label={t("community.name")} error={err}>{(id) => <Input id={id} maxLength={160} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("community.typeLabel")}>{(id) => <Select id={id} value={f.type} onChange={(e) => setF({ ...f, type: e.target.value as "area" | "university" })}><option value="area">{t("community.type.area")}</option><option value="university">{t("community.type.university")}</option></Select>}</Field>
            <Field label={t("community.region")}>{(id) => <Input id={id} maxLength={120} value={f.region} onChange={(e) => setF({ ...f, region: e.target.value })} />}</Field>
          </div>
          <Field label={t("listing.description")}>{(id) => <Textarea id={id} rows={3} maxLength={1000} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
          <div><p className="mb-1 text-sm font-medium">{t("community.centre")}</p><MapPicker value={loc} onChange={setLoc} height={240} /></div>
          <Notice tone="blue">{t("community.createNote")}</Notice>
          <Button type="submit" loading={create.isPending}>{t("community.create")}</Button>
        </form>
      </Card>
    </div>
  );
}

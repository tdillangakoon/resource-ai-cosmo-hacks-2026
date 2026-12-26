import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { CATEGORIES } from "../api/types";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorNotice, Field, Loading, Notice, PageHeader, Select, Textarea } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { formatRelative } from "../lib/format";
import { useGeolocation } from "../lib/geo";

export default function Wanted() {
  const { t, i18n } = useTranslation();
  const toast = useToast();
  const qc = useQueryClient();
  const geo = useGeolocation();
  const [text, setText] = useState("");
  const [category, setCategory] = useState("");
  const [communityId, setCommunityId] = useState("");
  const [nearMe, setNearMe] = useState(false);
  const [mineOnly, setMineOnly] = useState(false);
  const mine = useQuery({ queryKey: ["communities", "mine"], queryFn: api.communities.mine });
  const list = useQuery({ queryKey: ["wanted", mineOnly], queryFn: () => api.wanted.list({ mine: mineOnly || undefined }) });
  const post = useMutation({
    mutationFn: () => api.wanted.create({ text: text.trim(), category: category || undefined, community_id: communityId || undefined, ...(nearMe && geo.coords ? geo.coords : {}) }),
    onSuccess: () => { toast.push("success", t("wanted.posted")); setText(""); void qc.invalidateQueries({ queryKey: ["wanted"] }); },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  const close = useMutation({
    mutationFn: (id: string) => api.wanted.close(id),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["wanted"] }),
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  return (
    <>
      <PageHeader title={t("nav.wanted")} subtitle={t("wanted.sub")} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="h-fit lg:col-span-1">
          <h2 className="mb-3 font-semibold">{t("wanted.post")}</h2>
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 3) post.mutate(); }}>
            <Field label={t("wanted.text")}>{(id) => <Textarea id={id} rows={3} maxLength={500} required minLength={3} value={text} onChange={(e) => setText(e.target.value)} placeholder={t("wanted.placeholder")} />}</Field>
            <Field label={t("listing.category")}>{(id) => <Select id={id} value={category} onChange={(e) => setCategory(e.target.value)}><option value="">{t("wanted.anyCategory")}</option>{CATEGORIES.map((c) => <option key={c} value={c}>{t(`category.${c}`)}</option>)}</Select>}</Field>
            <Field label={t("nav.communities")}>{(id) => <Select id={id} value={communityId} onChange={(e) => setCommunityId(e.target.value)}><option value="">{t("wanted.anyCommunity")}</option>{mine.data?.filter((m) => m.status === "approved").map((m) => <option key={m.community_id} value={m.community_id}>{m.community_name}</option>)}</Select>}</Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={nearMe} onChange={(e) => { setNearMe(e.target.checked); if (e.target.checked && !geo.coords) geo.request(); }} />{t("wanted.nearMe")}</label>
            {nearMe && !geo.coords && <p className="text-xs text-amber-700">{geo.status === "denied" ? t("map.denied") : t("wanted.waitingLocation")}</p>}
            <Button type="submit" loading={post.isPending} className="w-full">{t("wanted.post")}</Button>
          </form>
          <p className="mt-3 text-xs text-slate-500">{t("wanted.privacyNote")}</p>
        </Card>
        <div className="space-y-4 lg:col-span-2">
          <div className="flex items-center justify-between"><h2 className="font-semibold">{t("wanted.listTitle")}</h2><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={mineOnly} onChange={(e) => setMineOnly(e.target.checked)} />{t("wanted.mineOnly")}</label></div>
          <Notice tone="blue">{t("wanted.matchInfo")}</Notice>
          {list.isLoading ? <Loading /> : list.isError ? <ErrorNotice message={errorMessage(list.error, t)} onRetry={() => list.refetch()} /> : !list.data?.length ? <EmptyState title={t("wanted.none")} /> : list.data.map((w) => (
            <Card key={w.id} className="flex items-start justify-between gap-4">
              <div>
                <p className="text-slate-900">{w.text}</p>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">{w.category && <Badge>{t(`category.${w.category}`)}</Badge>}<span>{w.posted_by}</span><span>·</span><span>{formatRelative(w.created_at, i18n.language)}</span></div>
              </div>
              {w.is_mine && <Button variant="secondary" size="sm" loading={close.isPending && close.variables === w.id} onClick={() => close.mutate(w.id)}>{t("wanted.close")}</Button>}
            </Card>
          ))}
        </div>
      </div>
    </>
  );
}

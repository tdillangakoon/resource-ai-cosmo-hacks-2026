import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ApiError, api } from "../api/client";
import type { Lang } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { CommunityBadge, StatusBadge } from "../components/Badges";
import { ImageIcon, PinIcon } from "../components/icons";
import { useToast } from "../components/Toast";
import { Badge, Button, Card, EmptyState, ErrorNotice, Field, Input, Loading, Modal, Notice, Textarea } from "../components/ui";
import { errorMessage } from "../lib/errors";

function Gallery({ images }: { images: { id: string; url: string }[] }) {
  const [i, setI] = useState(0);
  if (!images.length)
    return <div className="flex aspect-[4/3] items-center justify-center rounded-xl bg-slate-100 text-slate-300"><ImageIcon width={56} height={56} /></div>;
  return (
    <div>
      <div className="aspect-[4/3] overflow-hidden rounded-xl bg-slate-100">
        <img src={images[i].url} alt="" className="h-full w-full object-contain" />
      </div>
      {images.length > 1 && (
        <div className="mt-2 flex gap-2">
          {images.map((img, n) => (
            <button key={img.id} onClick={() => setI(n)} aria-label={`${n + 1}`} className={`h-16 w-16 overflow-hidden rounded-lg border-2 ${n === i ? "border-brand-600" : "border-transparent"}`}>
              <img src={img.url} alt="" className="h-full w-full object-cover" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ListingDetail() {
  const { id = "" } = useParams();
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const toast = useToast();
  const qc = useQueryClient();
  const decisionId = (loc.state as { decisionId?: string } | null)?.decisionId;
  const q = useQuery({ queryKey: ["listing", id], queryFn: () => api.listings.get(id), retry: false });
  const [qty, setQty] = useState(1);
  const [message, setMessage] = useState("");
  const [translation, setTranslation] = useState<{ text: string; ok: boolean } | null>(null);
  const [reportOpen, setReportOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [removeOpen, setRemoveOpen] = useState(false);

  const request = useMutation({
    mutationFn: () => api.exchanges.create({ listing_id: id, quantity: qty, message: message.trim() || undefined, decision_id: decisionId }),
    onSuccess: () => {
      toast.push("success", t("exchange.requested"));
      void qc.invalidateQueries({ queryKey: ["exchanges"] });
      nav("/requests");
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  const translate = useMutation({
    mutationFn: () => api.ai.translate(q.data!.description, i18n.resolvedLanguage as Lang),
    onSuccess: (r) => setTranslation({ text: r.text, ok: r.translated }),
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  const report = useMutation({
    mutationFn: () => api.listings.report(id, reason.trim()),
    onSuccess: () => { toast.push("success", t("listing.reported")); setReportOpen(false); setReason(""); },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  const remove = useMutation({
    mutationFn: () => api.listings.remove(id),
    onSuccess: () => { toast.push("success", t("listing.removed")); void qc.invalidateQueries({ queryKey: ["listings"] }); nav("/my-items"); },
    onError: (e) => { setRemoveOpen(false); toast.push("error", errorMessage(e, t)); },
  });

  if (q.isLoading) return <Loading />;
  if (q.error instanceof ApiError && q.error.status === 404)
    return <EmptyState title={t("errors.notFound")}><Link className="underline" to="/browse">{t("nav.browse")}</Link></EmptyState>;
  if (q.isError || !q.data) return <ErrorNotice message={errorMessage(q.error, t)} onRetry={() => q.refetch()} />;
  const l = q.data;
  const canRequest = l.status === "approved" && !l.is_owner;
  const maxQty = Math.max(1, l.quantity_available);

  return (
    <div className="grid gap-8 lg:grid-cols-2">
      <Gallery images={l.images} />
      <div className="space-y-5">
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <StatusBadge status={l.status} />
            <CommunityBadge name={l.community.name} verified={l.community.verified} type={l.community.type} />
          </div>
          <h1 className="text-2xl font-bold sm:text-3xl">{l.title}</h1>
          {l.price_label && <p className="mt-1 text-lg font-semibold text-brand-800">{l.price_label}</p>}
        </div>

        {l.status === "pending" && <Notice tone="amber">{t("listing.pendingReview")}</Notice>}
        {l.status === "rejected" && <Notice tone="red"><p className="font-medium">{t("listing.rejectedNote")}</p>{l.review_note && <p>{l.review_note}</p>}</Notice>}
        {["deactivated", "completed", "reserved"].includes(l.status) && <Notice tone="blue">{t(`listing.statusNote.${l.status}`)}</Notice>}

        <div className="flex flex-wrap gap-2">
          <Badge tone="teal">{t(`type.${l.listing_type}`)}</Badge>
          <Badge>{t(`category.${l.category}`)}</Badge>
          <Badge>{t(`condition.${l.condition}`)}</Badge>
          <Badge tone="blue">{t("listing.available", { count: l.quantity_available, total: l.quantity_total })}</Badge>
        </div>
        {l.area_name && <p className="inline-flex items-center gap-1.5 text-sm text-slate-700"><PinIcon width={16} height={16} />{l.area_name}</p>}

        <Card>
          <h2 className="mb-2 font-semibold">{t("listing.description")}</h2>
          <p className="whitespace-pre-line text-slate-700">{l.description || t("listing.noDescription")}</p>
          {l.description && (
            <div className="mt-3">
              <Button variant="ghost" size="sm" loading={translate.isPending} onClick={() => translate.mutate()} disabled={!user}>{t("listing.translate")}</Button>
              {!user && <span className="ml-2 text-xs text-slate-500">{t("listing.translateLogin")}</span>}
              {translation && (
                <div className="mt-2 rounded-md bg-slate-50 p-3 text-sm">
                  {translation.ok ? <><p className="whitespace-pre-line">{translation.text}</p><p className="mt-1 text-xs text-slate-500">{t("listing.machineTranslated")}</p></> : <p className="text-amber-700">{t("listing.translateFailed")}</p>}
                </div>
              )}
            </div>
          )}
        </Card>

        <p className="text-sm text-slate-600">
          {t("listing.postedBy", { name: l.owner.name })} · <span className="font-medium">{t("listing.completedBy", { count: l.owner.completed_exchanges })}</span>
        </p>

        {l.is_owner ? (
          <div className="flex flex-wrap gap-3">
            {["pending", "approved", "rejected"].includes(l.status) && <Link to={`/listings/${l.id}/edit`}><Button variant="secondary">{t("listing.edit")}</Button></Link>}
            {!["deactivated", "completed"].includes(l.status) && <Button variant="danger" onClick={() => setRemoveOpen(true)}>{t("listing.remove")}</Button>}
          </div>
        ) : canRequest ? (
          user ? (
            <Card className="space-y-3">
              <h2 className="font-semibold">{t("exchange.request")}</h2>
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); request.mutate(); }}>
                {l.quantity_available > 1 && <Field label={t("listing.quantity")}>{(fid) => <Input id={fid} type="number" min={1} max={maxQty} value={qty} onChange={(e) => setQty(Math.min(maxQty, Math.max(1, Number(e.target.value) || 1)))} />}</Field>}
                <Field label={t("exchange.message")}>{(fid) => <Textarea id={fid} rows={3} maxLength={500} value={message} onChange={(e) => setMessage(e.target.value)} />}</Field>
                <Button type="submit" loading={request.isPending} className="w-full">{t("exchange.request")}</Button>
                <p className="text-xs text-slate-500">{t("exchange.contactLocked")}</p>
              </form>
            </Card>
          ) : (
            <Notice tone="blue"><Link className="font-medium underline" to={`/login?next=${encodeURIComponent(loc.pathname)}`}>{t("listing.loginToRequest")}</Link></Notice>
          )
        ) : null}

        {l.location && l.is_owner && <p className="text-xs text-slate-500">{t("listing.exactLocationNote")}</p>}
        {user && !l.is_owner && l.status === "approved" && <button className="text-sm text-slate-500 underline hover:text-red-700" onClick={() => setReportOpen(true)}>{t("listing.report")}</button>}
      </div>

      <Modal open={reportOpen} onClose={() => setReportOpen(false)} title={t("listing.report")}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (reason.trim().length >= 3) report.mutate(); }}>
          <Field label={t("listing.reportReason")}>{(fid) => <Textarea id={fid} rows={3} maxLength={500} required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setReportOpen(false)}>{t("common.cancel")}</Button><Button type="submit" variant="danger" loading={report.isPending}>{t("listing.report")}</Button></div>
        </form>
      </Modal>
      <Modal open={removeOpen} onClose={() => setRemoveOpen(false)} title={t("listing.remove")}>
        <p className="mb-4 text-sm text-slate-700">{t("listing.removeConfirm")}</p>
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setRemoveOpen(false)}>{t("common.cancel")}</Button><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>{t("listing.remove")}</Button></div>
      </Modal>
    </div>
  );
}

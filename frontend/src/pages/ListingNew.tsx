import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { EMPTY_FORM, ListingForm, validate, type FormErrors, type FormValues } from "../components/ListingForm";
import { PhotoPicker } from "../components/PhotoPicker";
import { useToast } from "../components/Toast";
import { Button, Card, EmptyState, ErrorNotice, Loading, Notice, PageHeader } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { prepareImage } from "../lib/image";

export default function ListingNew() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const toast = useToast();
  const qc = useQueryClient();
  const mine = useQuery({ queryKey: ["communities", "mine"], queryFn: api.communities.mine });
  const approved = (mine.data ?? []).filter((m) => m.status === "approved");

  const [values, setValues] = useState<FormValues>(EMPTY_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [files, setFiles] = useState<File[]>([]);
  const [aiFields, setAiFields] = useState<Set<string>>(new Set());
  const [aiMessage, setAiMessage] = useState<{ tone: "blue" | "amber"; text: string } | null>(null);
  const [prohibited, setProhibited] = useState<{ reason: string; confirmed: boolean } | null>(null);
  const [progress, setProgress] = useState("");

  const firstCommunity = approved[0]?.community_id;
  useEffect(() => {
    // default to the only community, or the first one
    if (firstCommunity) setValues((v) => (v.community_id ? v : { ...v, community_id: firstCommunity }));
  }, [firstCommunity]);

  const assist = useMutation({
    mutationFn: async () => api.ai.listingFromPhoto(await prepareImage(files[0])),
    onSuccess: (r) => {
      if (!r.ai_used || !r.draft) {
        setAiMessage({ tone: "amber", text: t("listing.aiUnavailable") });
        return;
      }
      const d = r.draft;
      setValues((v) => ({ ...v, title: d.title, description: d.description ?? "", category: d.category ?? "", condition: d.condition ?? v.condition, listing_type: d.suggested_type ?? v.listing_type }));
      setAiFields(new Set(["title", "description", "category", "condition", "listing_type"]));
      setAiMessage({ tone: "blue", text: t("listing.aiReview") });
      setProhibited(d.prohibited ? { reason: d.prohibited_reason ?? "", confirmed: false } : null);
    },
    onError: (e) => setAiMessage({ tone: "amber", text: `${t("listing.aiUnavailable")} (${errorMessage(e, t)})` }),
  });

  const create = useMutation({
    mutationFn: async () => {
      const listing = await api.listings.create({
        community_id: values.community_id,
        title: values.title.trim(),
        description: values.description.trim(),
        category: values.category,
        condition: values.condition as "good",
        quantity: values.quantity,
        listing_type: values.listing_type as "donate",
        price_label: values.listing_type === "sell" ? values.price_label.trim() : undefined,
        unit_price_lkr: values.listing_type === "sell" ? Number(values.unit_price_lkr) : undefined,
        lat: values.location?.lat,
        lng: values.location?.lng,
        area_name: values.area_name.trim() || undefined,
      });
      for (let i = 0; i < files.length; i++) {
        setProgress(t("listing.uploading", { current: i + 1, total: files.length }));
        try {
          await api.listings.uploadImage(listing.id, await prepareImage(files[i]), `photo-${i + 1}.jpg`);
        } catch (e) {
          // the listing exists: send them to edit so they can retry the photos instead of losing everything
          toast.push("error", `${t("listing.photoFailed")} ${errorMessage(e, t)}`);
          return { listing, photosFailed: true };
        }
      }
      return { listing, photosFailed: false };
    },
    onSuccess: ({ listing, photosFailed }) => {
      void qc.invalidateQueries({ queryKey: ["listings"] });
      if (!photosFailed) toast.push("success", listing.status === "approved" ? t("listing.published") : t("listing.submitted"));
      nav(photosFailed ? `/listings/${listing.id}/edit` : `/listings/${listing.id}`);
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
    onSettled: () => setProgress(""),
  });

  function submit() {
    const e = validate(values, t);
    setErrors(e);
    if (Object.keys(e).length) return;
    if (prohibited && !prohibited.confirmed) return;
    create.mutate();
  }

  if (mine.isLoading) return <Loading />;
  if (mine.isError) return <ErrorNotice message={errorMessage(mine.error, t)} onRetry={() => mine.refetch()} />;
  if (approved.length === 0)
    return (
      <EmptyState title={t("listing.needCommunity")}>
        <Link className="font-medium text-brand-800 underline" to="/communities">{t("home.findCommunity")}</Link>
      </EmptyState>
    );

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("nav.postItem")} subtitle={t("listing.newSub")} />
      <Card className="mb-6 space-y-4">
        <h2 className="font-semibold">{t("listing.photos")}</h2>
        <PhotoPicker files={files} onChange={setFiles} max={5} disabled={create.isPending} />
        {files.length > 0 && (
          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" variant="secondary" loading={assist.isPending} onClick={() => assist.mutate()}>{t("listing.photoAssist")}</Button>
            <span className="text-xs text-slate-500">{t("listing.photoAssistHint")}</span>
          </div>
        )}
        {aiMessage && <Notice tone={aiMessage.tone}>{aiMessage.text}</Notice>}
        {prohibited && (
          <Notice tone="red">
            <p className="font-medium">{t("listing.aiProhibited")}{prohibited.reason ? `: ${prohibited.reason}` : ""}</p>
            <label className="mt-2 flex items-center gap-2">
              <input type="checkbox" checked={prohibited.confirmed} onChange={(e) => setProhibited({ ...prohibited, confirmed: e.target.checked })} />
              {t("listing.confirmAllowed")}
            </label>
          </Notice>
        )}
      </Card>
      <Card>
        <form onSubmit={(e) => { e.preventDefault(); submit(); }} noValidate>
          <ListingForm values={values} onChange={setValues} errors={errors} communities={approved} aiFields={aiFields} />
          <div className="mt-6 flex items-center gap-3">
            <Button type="submit" loading={create.isPending} disabled={!!prohibited && !prohibited.confirmed}>{t("listing.submit")}</Button>
            {progress && <span className="text-sm text-slate-600">{progress}</span>}
          </div>
          <p className="mt-3 text-xs text-slate-500">{t("listing.reviewNote")}</p>
        </form>
      </Card>
    </div>
  );
}

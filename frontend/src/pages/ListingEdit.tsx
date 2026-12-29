import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { ListingForm, validate, type FormErrors, type FormValues } from "../components/ListingForm";
import { PhotoPicker } from "../components/PhotoPicker";
import { CloseIcon } from "../components/icons";
import { useToast } from "../components/Toast";
import { Button, Card, ErrorNotice, Loading, Notice, PageHeader } from "../components/ui";
import { errorMessage } from "../lib/errors";
import { prepareImage } from "../lib/image";

export default function ListingEdit() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const nav = useNavigate();
  const toast = useToast();
  const qc = useQueryClient();
  const listing = useQuery({ queryKey: ["listing", id], queryFn: () => api.listings.get(id) });
  const [values, setValues] = useState<FormValues | null>(null);
  const [errors, setErrors] = useState<FormErrors>({});
  const [newFiles, setNewFiles] = useState<File[]>([]);

  const l = listing.data;
  useEffect(() => {
    if (l && !values)
      setValues({
        community_id: l.community.id, title: l.title, description: l.description, category: l.category, condition: l.condition,
        quantity: l.quantity_total, listing_type: l.listing_type, price_label: l.price_label ?? "", area_name: l.area_name ?? "",
        unit_price_lkr: String(l.unit_price_lkr ?? ""),
        location: l.location ? { lat: l.location.lat, lng: l.location.lng } : null,
      }); // prettier-ignore
  }, [l, values]);

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["listing", id] });
    void qc.invalidateQueries({ queryKey: ["listings"] });
  };
  const removeImage = useMutation({
    mutationFn: (imageId: string) => api.listings.deleteImage(id, imageId),
    onSuccess: refresh,
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });
  const save = useMutation({
    mutationFn: async () => {
      const v = values!;
      await api.listings.update(id, {
        title: v.title.trim(), description: v.description.trim(), category: v.category, condition: v.condition as "good",
        quantity: v.quantity, listing_type: v.listing_type as "donate",
        price_label: v.listing_type === "sell" ? v.price_label.trim() : undefined,
        unit_price_lkr: v.listing_type === "sell" ? Number(v.unit_price_lkr) : undefined,
        lat: v.location?.lat, lng: v.location?.lng, area_name: v.area_name.trim() || undefined,
      }); // prettier-ignore
      for (let i = 0; i < newFiles.length; i++) await api.listings.uploadImage(id, await prepareImage(newFiles[i]), `photo-${i + 1}.jpg`);
    },
    onSuccess: () => {
      refresh();
      toast.push("success", t("listing.saved"));
      nav(`/listings/${id}`);
    },
    onError: (e) => toast.push("error", errorMessage(e, t)),
  });

  if (listing.isLoading || (l && !values)) return <Loading />;
  if (listing.isError || !l || !values) return <ErrorNotice message={errorMessage(listing.error, t)} />;
  if (!l.is_owner) return <ErrorNotice message={t("errors.forbidden")} />;

  const room = 5 - l.images.length;
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("listing.edit")} />
      {l.status === "approved" && <div className="mb-4"><Notice tone="amber">{t("listing.editResubmits")}</Notice></div>}
      <Card>
        <form onSubmit={(e) => { e.preventDefault(); const er = validate(values, t); setErrors(er); if (!Object.keys(er).length) save.mutate(); }} noValidate>
          <ListingForm values={values} onChange={setValues} errors={errors} communities={[{ community_id: l.community.id, community_name: l.community.name, status: "approved", role: "member" }]} lockCommunity>
            <div>
              <h2 className="mb-2 text-sm font-medium text-slate-800">{t("listing.photos")}</h2>
              <div className="mb-3 flex flex-wrap gap-3">
                {l.images.map((img) => (
                  <div key={img.id} className="relative h-24 w-24 overflow-hidden rounded-lg border border-slate-200">
                    <img src={img.url} alt="" className="h-full w-full object-cover" />
                    <button type="button" aria-label={t("common.remove")} onClick={() => removeImage.mutate(img.id)} className="absolute right-1 top-1 rounded-full bg-slate-900/70 p-1 text-white"><CloseIcon width={12} height={12} /></button>
                  </div>
                ))}
              </div>
              {room > 0 && <PhotoPicker files={newFiles} onChange={setNewFiles} max={room} />}
            </div>
          </ListingForm>
          <div className="mt-6 flex gap-3">
            <Button type="submit" loading={save.isPending}>{t("common.save")}</Button>
            <Button type="button" variant="secondary" onClick={() => nav(-1)}>{t("common.cancel")}</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

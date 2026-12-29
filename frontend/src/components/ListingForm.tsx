import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { CATEGORIES, CONDITIONS, LISTING_TYPES, type Membership } from "../api/types";
import type { Coords } from "../lib/geo";
import CategorySelect from "./CategorySelect";
import { MapPicker } from "./MapPicker";
import { Badge, Field, Input, Notice, Select, Textarea } from "./ui";

export interface FormValues {
    community_id: string;
    title: string;
    description: string;
    category: string;
    condition: string;
    quantity: number;
    listing_type: string;
    price_label: string;
    unit_price_lkr: string;
    area_name: string;
    location: Coords | null;
}

export const EMPTY_FORM: FormValues = {
    community_id: "", title: "", description: "", category: "", condition: "good", quantity: 1,
    listing_type: "donate", price_label: "", unit_price_lkr: "", area_name: "", location: null,
}; // prettier-ignore

export type FormErrors = Partial<Record<keyof FormValues, string>>;

export function validate(v: FormValues, t: (k: string) => string): FormErrors {
    const e: FormErrors = {};
    if (!v.community_id) e.community_id = t("listing.errCommunity");
    if (v.title.trim().length < 3) e.title = t("listing.errTitle");
    if (!v.category) e.category = t("listing.errCategory");
    if (!Number.isInteger(v.quantity) || v.quantity < 1 || v.quantity > 1000) e.quantity = t("listing.errQuantity");
    const price = Number(v.unit_price_lkr);
    if (v.listing_type === "sell" && (!Number.isInteger(price) || price < 1)) e.unit_price_lkr = t("listing.errPrice");
    return e;
}

interface Props {
    values: FormValues;
    onChange: (v: FormValues) => void;
    errors: FormErrors;
    communities: Membership[];
    lockCommunity?: boolean;
    aiFields?: ReadonlySet<string>;
    children?: ReactNode; // photos
}

export function ListingForm({ values: v, onChange, errors, communities, lockCommunity, aiFields, children }: Props) {
    const { t } = useTranslation();
    const set = <K extends keyof FormValues>(k: K, val: FormValues[K]) => onChange({ ...v, [k]: val });
    const ai = (k: string) => aiFields?.has(k) && <Badge tone="blue">{t("listing.aiBadge")}</Badge>;
    const lbl = (k: string, text: string) => <span className="inline-flex items-center gap-2">{text}{ai(k)}</span>;

    return (
        <div className="space-y-5">
            <Notice tone="amber">{t("listing.prohibited")}</Notice>

            <Field label={t("listing.community")} error={errors.community_id}>
                {(id) => (
                    <Select id={id} value={v.community_id} disabled={lockCommunity} onChange={(e) => set("community_id", e.target.value)}>
                        <option value="">{t("listing.chooseCommunity")}</option>
                        {communities.map((m) => <option key={m.community_id} value={m.community_id}>{m.community_name}</option>)}
                    </Select>
                )}
            </Field>

            <Field label={lbl("title", t("listing.title"))} error={errors.title}>
                {(id) => <Input id={id} maxLength={160} value={v.title} onChange={(e) => set("title", e.target.value)} />}
            </Field>

            <Field label={lbl("description", t("listing.description"))}>
                {(id) => <Textarea id={id} rows={4} maxLength={2000} value={v.description} onChange={(e) => set("description", e.target.value)} />}
            </Field>

            <div className="grid gap-4 sm:grid-cols-3">
                <Field label={lbl("category", t("listing.category"))} error={errors.category}>
                    {(id) => <CategorySelect id={id} value={v.category} options={CATEGORIES} onChange={(c) => set("category", c)} />}
                </Field>
                <Field label={lbl("condition", t("listing.condition"))}>
                    {(id) => (
                        <Select id={id} value={v.condition} onChange={(e) => set("condition", e.target.value)}>
                            {CONDITIONS.map((c) => <option key={c} value={c}>{t(`condition.${c}`)}</option>)}
                        </Select>
                    )}
                </Field>
                <Field label={t("listing.quantity")} error={errors.quantity}>
                    {(id) => <Input id={id} type="number" min={1} max={1000} value={v.quantity} onChange={(e) => set("quantity", Number(e.target.value))} />}
                </Field>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
                <Field label={lbl("listing_type", t("listing.type"))}>
                    {(id) => (
                        <Select id={id} value={v.listing_type} onChange={(e) => set("listing_type", e.target.value)}>
                            {LISTING_TYPES.map((c) => <option key={c} value={c}>{t(`type.${c}`)}</option>)}
                        </Select>
                    )}
                </Field>
                {v.listing_type === "sell" && (
                    <Field label={t("listing.unitPrice")} hint={t("listing.unitPriceHint")} error={errors.unit_price_lkr}>
                        {(id) => (
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium text-slate-600">LKR</span>
                <Input id={id} type="number" min={1} step={1} placeholder="10" value={v.unit_price_lkr} onChange={(e) => set("unit_price_lkr", e.target.value)} />
              </div>
            )}
                    </Field>
                )}
            </div>

            {children}

            <fieldset className="space-y-3">
                <legend className="text-sm font-medium text-slate-800">{t("listing.locationTitle")}</legend>
                <p className="text-xs text-slate-500">{t("listing.location")}</p>
                <MapPicker value={v.location} onChange={(c) => set("location", c)} />
                <Field label={t("listing.areaName")} hint={t("listing.areaNameHint")}>
                    {(id) => <Input id={id} maxLength={120} value={v.area_name} onChange={(e) => set("area_name", e.target.value)} />}
                </Field>
            </fieldset>
        </div>
    );
}
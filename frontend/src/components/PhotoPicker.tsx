import { useEffect, useMemo, useRef } from "react";
import { useTranslation } from "react-i18next";
import { CameraIcon, CloseIcon } from "./icons";
import { Button } from "./ui";

interface Props {
  files: File[];
  onChange: (files: File[]) => void;
  max: number;
  disabled?: boolean;
}

export function PhotoPicker({ files, onChange, max, disabled }: Props) {
  const { t } = useTranslation();
  const input = useRef<HTMLInputElement>(null);
  const urls = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files]);
  useEffect(() => () => urls.forEach((u) => URL.revokeObjectURL(u)), [urls]);

  return (
    <div>
      <div className="flex flex-wrap gap-3">
        {files.map((f, i) => (
          <div key={`${f.name}-${i}`} className="relative h-24 w-24 overflow-hidden rounded-lg border border-slate-200">
            <img src={urls[i]} alt={f.name} className="h-full w-full object-cover" />
            <button type="button" aria-label={t("common.remove")} onClick={() => onChange(files.filter((_, j) => j !== i))} className="absolute right-1 top-1 rounded-full bg-slate-900/70 p-1 text-white">
              <CloseIcon width={12} height={12} />
            </button>
          </div>
        ))}
        {files.length < max && (
          <button type="button" disabled={disabled} onClick={() => input.current?.click()} className="flex h-24 w-24 flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed border-slate-300 text-xs text-slate-500 hover:border-brand-500 hover:text-brand-700">
            <CameraIcon /> {t("listing.addPhoto")}
          </button>
        )}
      </div>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        hidden
        data-testid="photo-input"
        onChange={(e) => {
          const picked = Array.from(e.target.files ?? []);
          onChange([...files, ...picked].slice(0, max));
          e.target.value = "";
        }}
      />
      <p className="mt-2 text-xs text-slate-500">{t("listing.photoHint", { max })}</p>
      {files.length >= max && <Button type="button" variant="ghost" size="sm" disabled>{t("listing.maxPhotos")}</Button>}
    </div>
  );
}

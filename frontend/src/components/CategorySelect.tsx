import { useState } from "react";
import { useTranslation } from "react-i18next";

type Props = { id?: string; value: string; options: readonly string[]; onChange: (v: string) => void };

export default function CategorySelect({ id, value, options, onChange }: Props) {
    const { t, i18n } = useTranslation();
    const [query, setQuery] = useState<string | null>(null); // null = closed
    const label = (c: string) => t(`category.${c}`);

    const matches = [...options]
        .sort((a, b) =>
            a === "other" ? 1 : b === "other" ? -1 : label(a).localeCompare(label(b), i18n.language))
        .filter((c) => label(c).toLowerCase().includes((query ?? "").toLowerCase()));

    return (
        <div className="relative">
            <input
                id={id}
                autoComplete="off"
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
                value={query ?? (value ? label(value) : "")}
                onFocus={() => setQuery("")}
                onChange={(e) => setQuery(e.target.value)}
                onBlur={() => setQuery(null)}
            />
            {query !== null && (
                <ul className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-lg border bg-white shadow">
                    {matches.map((c) => (
                        <li key={c}>
                            <button
                                type="button"
                                className="w-full px-3 py-2 text-left hover:bg-gray-100"
                                onMouseDown={() => { onChange(c); setQuery(null); }}
                            >
                                {label(c)}
                            </button>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    );
}
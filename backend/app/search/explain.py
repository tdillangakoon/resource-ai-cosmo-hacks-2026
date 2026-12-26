"""Template explanations built only from evidence the backend computed (spec 10.5).
The LLM never writes numbers: if you add an LLM rewrite later, pass it this string and keep these facts."""


def build_reason(
    *,
    mode: str,
    matched_semantic: bool,
    matched_keyword: bool,
    category: str,
    distance_km: float | None,
    condition: str,
    quantity_available: int,
    listing_type: str,
) -> str:
    if mode == "browse":
        parts = ["Recent listing in your area" if distance_km is not None else "Recent listing"]
    elif matched_semantic and matched_keyword:
        parts = [f"Matches your search by meaning and keywords ({category})"]
    elif matched_semantic:
        parts = [f"Matches your search by meaning ({category})"]
    else:
        parts = [f"Matches your search keywords ({category})"]
    if distance_km is not None:
        parts.append(f"{distance_km:.1f} km away")
    parts.append(f"{condition} condition")
    parts.append(f"{quantity_available} available")
    parts.append(
        {"donate": "free", "swap": "swap", "borrow": "borrow", "sell": "for sale"}.get(
            listing_type, listing_type
        )
    )
    return ", ".join(parts)

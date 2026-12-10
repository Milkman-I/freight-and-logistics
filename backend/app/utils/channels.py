from typing import Any

RAIL_DISPLAY_NAMES: dict[str, str] = {
    "ach": "US ACH",
    "wire": "FedWire",
    "fednow": "FedNow",
    "sepa": "SEPA",
    "fp": "Faster Payments",
    "mena_local": "Local Bank",
    "aud_local": "Local Bank",
    "bob_local": "Local Bank",
    "ngn_local": "Local Bank",
    "brl_pix": "PIX",
    "spei": "SPEI",
    "chf_sic_ach": "Swiss SIC",
    "chf_sic_rtgs": "Swiss RTGS",
    "cop_breb": "Bre-B",
    "swift": "SWIFT",
    "cad_eft": "EFT",
    "pkr_raast": "Raast",
    "inr_upi": "UPI",
    "hkd_fps": "FPS",
    "try_fast": "FAST",
    "base": "Base",
    "base-sepolia": "Base Sepolia",
    "ethereum": "Ethereum",
    "geth": "Ethereum",
    "sepolia": "Ethereum Sepolia",
    "polygon": "Polygon",
    "arbitrum": "Arbitrum",
    "optimism": "Optimism",
    "solana": "Solana",
    "solana-local": "Solana",
    "tron": "Tron",
    "starknet": "Starknet",
    "starknet-sepolia": "Starknet Sepolia",
}

CURRENCY_PRIORITY: dict[str, int] = {
    cur: idx
    for idx, cur in enumerate(
        [
            "USD",
            "USDC",
            "EUR",
            "EURC",
            "GBP",
            "AED",
            "AUD",
            "CAD",
            "CHF",
            "MXN",
            "BRL",
            "NGN",
            "USDT",
        ]
    )
}

SPEED_RANKS: dict[str, int] = {
    "instant": 0,
    "5 minutes": 1,
    "< 6 hours": 2,
    "up to 24 hours": 3,
    "1-2 days": 4,
    "t+1": 5,
}


def format_rail_display_name(rail: str) -> str:
    """Return a clean human-readable display name for a Due rail code."""
    key = rail.strip().lower()
    if key in RAIL_DISPLAY_NAMES:
        return RAIL_DISPLAY_NAMES[key]
    if key.endswith("_local"):
        return "Local Bank"
    if key.endswith("_ewallet"):
        return "E-Wallet"
    return " ".join(part.capitalize() for part in key.replace("-", "_").split("_") if part)


def speed_rank(speed: Any) -> int:
    """Return numeric sort rank for a channel speed label."""
    if not isinstance(speed, str):
        return 9
    return SPEED_RANKS.get(speed.strip().lower(), 8)


def float_or_zero(value: Any) -> float:
    """Convert value to float or return 0.0 on invalid input."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def enrich_and_sort_channels(raw: Any) -> Any:
    """Attach clean railDisplayName/displayLabel/speedRank and sort by priority, fee, and speed."""
    if isinstance(raw, list):
        items = raw
        wrapper_key: str | None = None
    elif isinstance(raw, dict):
        if isinstance(raw.get("channels"), list):
            items = raw["channels"]
            wrapper_key = "channels"
        elif isinstance(raw.get("items"), list):
            items = raw["items"]
            wrapper_key = "items"
        else:
            return raw
    else:
        return raw

    enriched: list[Any] = []
    for ch in items:
        if not isinstance(ch, dict):
            enriched.append(ch)
            continue
        rail = str(ch.get("rail") or "").strip()
        currency = str(ch.get("currencyCode") or "").strip().upper()
        rail_settings = ch.get("railSettings") if isinstance(ch.get("railSettings"), dict) else {}
        speed = rail_settings.get("speed")
        rail_display = format_rail_display_name(rail) if rail else ""
        display_label = (
            f"{currency} · {rail_display}"
            if currency and rail_display
            else (currency or rail_display)
        )
        enriched.append(
            {
                **ch,
                "railDisplayName": rail_display,
                "displayLabel": display_label,
                "speedRank": speed_rank(speed),
            }
        )

    def _sort_key(ch: Any) -> tuple[int, str, float, float, int, int, str]:
        if not isinstance(ch, dict):
            return (9999, "", 0.0, 0.0, 9, 9, "")
        cur = str(ch.get("currencyCode") or "").strip().upper()
        ch_type = str(ch.get("type") or "")
        type_rank = 0 if ch_type == "deposit" else (1 if ch_type == "static_deposit" else 2)
        return (
            CURRENCY_PRIORITY.get(cur, 999),
            cur,
            float_or_zero(ch.get("feeBps")),
            float_or_zero(ch.get("feeFixed")),
            int(ch.get("speedRank", 9)),
            type_rank,
            str(ch.get("rail") or ""),
        )

    enriched.sort(key=_sort_key)
    if wrapper_key is None:
        return enriched
    return {**raw, wrapper_key: enriched}

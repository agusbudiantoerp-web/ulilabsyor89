"""Fail-closed engine visibility policy for the integrated workspace."""

ALL_ENGINES = (
    "Overview",
    "IDX Terminal",
    "PE/VC Investment Engine",
    "TSFA Dual Market",
    "AI Equity Research V2",
    "3i · Macro & Global Intelligence",
)


def engines_for_role(role: str | None) -> tuple[str, ...]:
    """Expose non-AI engines only to admins until they have native RBAC."""
    normalized = str(role or "").strip().lower()
    if normalized == "admin":
        return ALL_ENGINES
    if normalized == "viewer":
        return ("Overview", "AI Equity Research V2")
    if normalized in {"analyst", "portfolio_manager"}:
        return ("Overview", "3i · Macro & Global Intelligence", "AI Equity Research V2")
    return ("Overview",)

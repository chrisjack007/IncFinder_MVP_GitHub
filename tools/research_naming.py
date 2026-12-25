"""Export a reference status after the source dictionary has been validated."""

UNCLASSIFIED = "Inc Unclassified"
LEGACY_EMPTY = "No_Inc"  # naming: legacy-input
LEGACY_UPPER = "NO_Inc"  # naming: legacy-input
NONCANONICAL = "Inc_Unclassified"  # naming: legacy-input


def reference_status_for_output(value: str | None, *, uppercase_verified: bool = False) -> str | None:
    """Map only an explicit empty reference. Never use this to infer a prediction."""
    if value == LEGACY_UPPER and not uppercase_verified:
        raise ValueError("Confirm the uppercase reference code in the source dictionary")
    if value in (LEGACY_EMPTY, LEGACY_UPPER):
        return UNCLASSIFIED
    if value and any(code in value for code in (LEGACY_EMPTY, LEGACY_UPPER, NONCANONICAL)):
        raise ValueError("Ambiguous reference status: check the original labels")
    return value

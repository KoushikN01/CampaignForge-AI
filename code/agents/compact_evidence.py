"""Remove only redundant candidate eligibility fields from model payloads."""
from copy import deepcopy


def compact_evidence(result):
    result = deepcopy(result)
    if result.get("tool") != "get_core_evidence":
        return result
    for candidate in result.get("data", {}).get("candidates", []):
        eligibility = candidate.get("eligibility") or {}
        for key in ("ad_variant_id", "scope_id", "cpo_usd", "net_contribution_usd", "remaining_capacity"):
            if key in eligibility and key in candidate and eligibility[key] == candidate[key]:
                eligibility.pop(key)
        for key, parent, field in (("confirmed_outcomes", "outcome", "confirmed_outcomes"), ("secondary_value", "secondary", "value"), ("secondary_limit_met", "secondary", "meets_limit"), ("region", "scope", "region")):
            if key in eligibility and field in (candidate.get(parent) or {}) and eligibility[key] == candidate[parent][field]:
                eligibility.pop(key)
    return result

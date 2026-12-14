import json
import re


def collect_required(registry, evidence):
    question = registry.request["question"].lower()
    core = evidence["get_core_evidence"]["data"]
    def retrieve(name, args):
        key = name if not args else name + ":" + json.dumps(args, sort_keys=True, ensure_ascii=False)
        if key not in evidence:
            result = registry.execute(name, args)
            evidence[key] = result
            return name, args, result
    if re.search(r"\b(compare|comparison|experiment|a/b|test)\b", question) and core.get("available_comparison_ids"):
        result = retrieve("get_comparisons", {})
        if result: yield result
    if re.search(r"\b(creative|video|image|visual|carousel|opening|scene|hook|frame)\b", question):
        candidates = [x for x in core.get("candidates", []) if x.get("media_path") and x.get("client_ad") and x.get("scope_eligible")]
        candidates.sort(key=lambda x: (not bool(x.get("video_segments")), x["ad_variant_id"]))
        seen = set()
        for ad in candidates:
            aid = ad["ad_variant_id"]
            if aid in seen: continue
            if len(seen) >= 3: break
            seen.add(aid)
            result = retrieve("inspect_ad_media", {"ad_id": aid})
            if result: yield result


def protect_enrichment(data, evidence):
    comparisons = {}
    for result in evidence.values():
        if result.get("tool") == "get_comparisons":
            comparisons.update({x["comparison_id"]: x for x in result["data"]})
    for row in data["comparisons"]:
        if row["status"] == "analyzed":
            source = comparisons[row["comparison_id"]]
            row["varied"] = source["changed_elements"]
            row["held_fixed"] = source["held_fixed"]
            findings = []
            for arm in source["arms"]:
                m = arm["metrics"]
                sec = m["secondary"]
                findings.append(f"{arm['arm_id']}: spend USD {m['spend_usd']}, confirmed outcomes {m['outcome']['confirmed_outcomes']}, CPO {m['cpo_usd']}, secondary {sec['value']}% ({sec['status']}), meets limit {sec['meets_limit']}.")
            row["finding"] = " ".join(findings) + " Interpret differences in light of the recorded treatments and assignment method."
        else:
            # No verified experiment pricing parser yet; omit unsupported feasibility claims.
            for key in ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline"):
                row.pop(key, None)
    return data
import json
import re


def collect_required(registry, evidence):
    question = registry.request["question"].lower()
    core = evidence["get_core_evidence"]["data"]
    def retrieve(name, args):
        key = name if not args else name + ":" + json.dumps(args, sort_keys=True, ensure_ascii=False)
        if key not in evidence:
            result = registry.execute(name, args)
            evidence[key] = result
            return name, args, result
    if re.search(r"\b(compare|comparison|experiment|a/b|test)\b", question) and core.get("available_comparison_ids"):
        result = retrieve("get_comparisons", {})
        if result: yield result
    if re.search(r"\b(creative|video|image|visual|carousel|opening|scene|hook|frame)\b", question):
        candidates = [x for x in core.get("candidates", []) if x.get("media_path") and x.get("client_ad") and x.get("scope_eligible")]
        candidates.sort(key=lambda x: (not bool(x.get("video_segments")), x["ad_variant_id"]))
        seen = set()
        for ad in candidates:
            aid = ad["ad_variant_id"]
            if aid in seen: continue
            if len(seen) >= 3: break
            seen.add(aid)
            result = retrieve("inspect_ad_media", {"ad_id": aid})
            if result: yield result


def protect_enrichment(data, evidence):
    comparisons = {}
    for result in evidence.values():
        if result.get("tool") == "get_comparisons":
            comparisons.update({x["comparison_id"]: x for x in result["data"]})
    for row in data["comparisons"]:
        if row["status"] == "analyzed":
            source = comparisons[row["comparison_id"]]
            row["varied"] = source["changed_elements"]
            row["held_fixed"] = source["held_fixed"]
            findings = []
            for arm in source["arms"]:
                m = arm["metrics"]
                sec = m["secondary"]
                findings.append(f"{arm['arm_id']}: spend USD {m['spend_usd']}, confirmed outcomes {m['outcome']['confirmed_outcomes']}, CPO {m['cpo_usd']}, secondary {sec['value']}% ({sec['status']}), meets limit {sec['meets_limit']}.")
            row["finding"] = " ".join(findings) + " Interpret differences in light of the recorded treatments and assignment method."
        else:
            # No verified experiment pricing parser yet; omit unsupported feasibility claims.
            for key in ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline"):
                row.pop(key, None)
    return data

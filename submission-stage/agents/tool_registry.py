
import json

from google.genai import types

from agents.media_analyzer import MediaAnalyzer

from engine.optimizer import optimize_budget
from engine.performance import aggregate_ad_performance
from engine.constraints import evaluate_case_constraints

from tools.requests import get_request
from tools.briefs import get_brief_evidence
from tools.evidence import get_resolved_evidence

from engine.analysis import (
    analyze_comparisons,
    analyze_peer_benchmarks,
    analyze_reporting_window,
)


class MarketingToolRegistry:

    def __init__(
        self,
        case_id,
        sample=False,
        client=None,
    ):

        self.case_id = case_id
        self.sample = sample
        self.client = client

        self._media_analyzer = None
        self._inspected_ads = set()
        self.max_media_ads = 6

        self.request = get_request(
            case_id,
            sample,
        ).to_dict()

        self._evidence = None
        self._performance = None
        self._cache = {}

        self.handlers = {
            "get_core_evidence": self.core_evidence,
            "get_comparisons": self.comparisons,
            "get_peer_benchmarks": self.peer_benchmarks,
            "get_source_evidence": self.source_evidence,
            "inspect_ad_media": self.inspect_ad_media,
        }

    def evidence(self):

        if self._evidence is None:

            self._evidence = get_resolved_evidence(
                self.case_id,
                self.sample,
            )

        return self._evidence

    def advertisements(self):

        if self._performance is None:

            self._performance = aggregate_ad_performance(
                self.evidence()
            )

        return self._performance

    def core_evidence(self):

        advertisements = self.advertisements()

        performance = {
            "request": self.request,
            "advertisements": advertisements,
        }

        constraints = evaluate_case_constraints(
            performance
        )

        optimization = optimize_budget(
            performance
        )

        constraint_index = {
            (
                candidate["scope_id"],
                candidate["ad_variant_id"],
            ): candidate

            for candidate
            in constraints["candidates"]
        }

        candidates = []

        for ad in advertisements:

            key = (
                ad["scope_id"],
                ad["ad_variant_id"],
            )

            candidates.append({
                "ad_variant_id":
                    ad["ad_variant_id"],

                "scope_id":
                    ad["scope_id"],

                "scope":
                    ad["scope"],

                "ad_source":
                    ad["ad_source"],

                "client_ad":
                    ad["client_ad"],

                "scope_eligible":
                    ad["scope_eligible"],

                "ad_copy":
                    ad["ad_copy"],

                "cta":
                    ad["cta"],

                "media_path":
                    ad["media_path"],

                "delivery_ids":
                    ad["delivery_ids"],

                "spend_usd":
                    ad["spend_usd"],

                "impressions":
                    ad["impressions"],

                "clicks":
                    ad["clicks"],

                "ctr_pct":
                    ad["ctr_pct"],

                "cpc_usd":
                    ad["cpc_usd"],

                "cpo_usd":
                    ad["cpo_usd"],

                "net_contribution_usd":
                    ad["net_contribution_usd"],

                "financial":
                    ad.get("financial"),

                "outcome":
                    ad["outcome"],

                "secondary":
                    ad["secondary"],

                "scope_max_spend_usd":
                    ad["scope_max_spend_usd"],

                "ad_max_spend_usd":
                    ad["ad_max_spend_usd"],

                "remaining_capacity":
                    ad["remaining_capacity"],

                "active_limit":
                    ad["active_limit"],

                "video_segments":
                    ad["video_segments"],

                "eligibility":
                    constraint_index.get(key),
            })

        evidence = self.evidence()

        return {
            "budget_optimization": optimization,

            "campaign_brief":
                get_brief_evidence(
                    self.request["campaign_id"]
                ),

            "candidates": candidates,

            "reporting_windows": [
                analyze_reporting_window(
                    ad,
                    self.request["decision_deadline"],
                )

                for ad in advertisements

                if (
                    ad["outcome"]["status"]
                    != "confirmed"

                    or (
                        self.request["secondary_metric"]

                        and ad["secondary"]["status"]
                        != "confirmed"
                    )
                )
            ],

            "future_ad_limits":
                evidence.get(
                    "future_ad_limits",
                    [],
                ),

            "available_comparison_ids": [
                comparison["comparison_id"]

                for comparison
                in evidence.get(
                    "comparisons",
                    [],
                )
            ],

            "peer_delivery_count": len(
                evidence.get(
                    "peer_evidence",
                    {},
                ).get(
                    "deliveries",
                    [],
                )
            ),
        }

    def comparisons(self):

        return analyze_comparisons(
            self.evidence()
        )

    def peer_benchmarks(self):

        return analyze_peer_benchmarks(
            self.evidence()
        )

    def source_evidence(self):

        evidence = self.evidence()

        keys = [
            "scopes",
            "deliveries",
            "outcome_reports",
            "secondary_reports",
            "known_ad_limits",
            "ab_tests",
            "video_segments",
        ]

        return {
            key: evidence.get(key, [])
            for key in keys
        }

    def allowed_media_ad_ids(self):

        allowed = {
            ad["ad_variant_id"]
            for ad in self.advertisements()
        }

        for comparison in self.comparisons():

            for arm in comparison.get("arms", []):

                allowed.update(
                    arm.get("ad_variant_ids", [])
                )

        peer_key = (
            "get_peer_benchmarks",
            "{}",
        )

        if peer_key in self._cache:

            for peer in self._cache[peer_key]:

                ad_id = peer.get(
                    "ad_variant_id"
                )

                if ad_id:
                    allowed.add(ad_id)

        return allowed

    def inspect_ad_media(self, ad_id):

        if not isinstance(ad_id, str):

            raise ValueError(
                "ad_id must be a string"
            )

        if not ad_id.strip():

            raise ValueError(
                "ad_id cannot be empty"
            )

        if ad_id not in self.allowed_media_ad_ids():

            raise ValueError(
                f"Advertisement {ad_id} is not "
                "authorized for this request"
            )

        if self.client is None:

            raise RuntimeError(
                "Media inspection requires an LLM client"
            )

        if (
            ad_id not in self._inspected_ads

            and len(self._inspected_ads)
            >= self.max_media_ads
        ):

            raise RuntimeError(
                "Per-case media inspection limit reached"
            )

        if self._media_analyzer is None:

            self._media_analyzer = MediaAnalyzer(
                self.client
            )

        self._inspected_ads.add(ad_id)

        return self._media_analyzer.analyze_ad(
            ad_id,
            case_id=self.case_id,
        )

    def execute(self, name, arguments=None):

        if name not in self.handlers:

            raise ValueError(
                f"Unknown tool: {name}"
            )

        if arguments is None:
            arguments = {}

        if not isinstance(arguments, dict):

            raise ValueError(
                "Tool arguments must be an object"
            )

        if name == "inspect_ad_media":

            if set(arguments) != {"ad_id"}:

                raise ValueError(
                    "Media inspection requires "
                    "exactly one ad_id argument"
                )

            if not isinstance(
                arguments["ad_id"],
                str,
            ):

                raise ValueError(
                    "ad_id must be a string"
                )

            if not arguments["ad_id"].strip():

                raise ValueError(
                    "ad_id cannot be empty"
                )

        elif arguments:

            raise ValueError(
                "Case-bound tools take no arguments"
            )

        cache_key = (
            name,
            json.dumps(
                arguments,
                sort_keys=True,
                ensure_ascii=False,
            ),
        )

        cached = cache_key in self._cache

        if cached:

            data = self._cache[cache_key]

        else:

            data = self.handlers[name](
                **arguments
            )

            cacheable = (
                name != "inspect_ad_media"

                or data.get("status") in {
                    "analyzed",
                    "no_media",
                }
            )

            if cacheable:

                self._cache[cache_key] = data

        return {
            "case_id": self.case_id,
            "tool": name,
            "arguments": arguments,
            "cached": cached,
            "data": data,
        }

    def declarations(self):

        descriptions = {

            "get_core_evidence": (
                "Mandatory first tool. Retrieve the "
                "campaign brief, candidate performance, "
                "eligibility, spending constraints, "
                "deterministic budget optimization, "
                "financial evidence, report IDs, "
                "reporting uncertainty, future limits "
                "and available comparisons in one "
                "response. Use the calculated "
                "allocations and unallocated budget."
            ),

            "get_comparisons": (
                "Retrieve detailed A/B experiment arms, "
                "changed elements, held-fixed settings "
                "and calculated performance. "
                "Use only when relevant to the request."
            ),

            "get_peer_benchmarks": (
                "Retrieve peer advertisement metrics "
                "when relevant to the question. "
                "Peers cannot receive client budget. "
                "Do not assume comparability without "
                "checking measurement definitions "
                "and audience settings."
            ),

            "get_source_evidence": (
                "Retrieve original reporting records, "
                "revisions, deliveries, spending limits "
                "and source identifiers when core "
                "evidence is insufficient."
            ),
        }

        declarations = [

            types.FunctionDeclaration(
                name=name,
                description=description,
                parameters={
                    "type": "OBJECT",
                    "properties": {},
                },
            )

            for name, description
            in descriptions.items()
        ]

        declarations.append(

            types.FunctionDeclaration(

                name="inspect_ad_media",

                description=(
                    "Inspect actual image, video or "
                    "ordered carousel media belonging "
                    "to a relevant advertisement. "
                    "Returns observed visual text, "
                    "products, CTA, offers, scenes, "
                    "approximate video timestamps "
                    "and source fingerprints. "
                    "Use when the request requires "
                    "creative analysis or visual "
                    "recommendations. "
                    "Do not use for budget-only "
                    "questions unless visual evidence "
                    "is an explicit requirement."
                ),

                parameters={
                    "type": "OBJECT",

                    "properties": {

                        "ad_id": {
                            "type": "STRING",

                            "description": (
                                "Relevant advertisement "
                                "identifier returned by "
                                "the evidence tools"
                            ),
                        },
                    },

                    "required": [
                        "ad_id",
                    ],
                },
            )
        )

        return [
            types.Tool(
                function_declarations=declarations
            )
        ]

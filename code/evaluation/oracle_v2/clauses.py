"""Request-text clause parser.

Every sentence of the question is put in exactly one class:
  parsed     -> a constraint / deliverable clause the oracle models (recorded with its span)
  benign     -> wording that asks for an explanation, defines the outcome, or restates a rule
                the core model already applies (cutoff, eligibility, secondary limit)
  unparsed   -> anything else; the case becomes parse_status 'partial' unless an
                annotation (annotations.json) resolves it explicitly.
"""
import re
from fractions import Fraction

SENT_SPLIT = re.compile(r'(?<=[.?!])\s+(?=[A-Z“"])')


def sentences(q):
    out, pos = [], 0
    for s in SENT_SPLIT.split(q):
        i = q.find(s, pos)
        out.append((i, i + len(s), s))
        pos = i + len(s)
    return out


# ---- benign patterns (do not change the allocation model) -------------------------------
BENIGN = [
    r"^(Count|Credit|Use paid, fulfilled|Use the first paid app order|Each eligible company counts|A first app order counts|A workspace counts|A gift claim counts|An Air Monarch IV order counts|An order counts|A merchant counts|A (household|company|developer|builder|business|customer|shopper|participant) counts)",
    r"\?$",  # questions: asks only; constraint words inside questions are re-checked below
    r"^Explain which breakdown matters\.$",
    r"^A past campaign report looks stronger\.$",
    r"^Account note: Use the available room in each approved market where the delivery-level results support it\.$",
    r"^Give the current rollout allocation and recommend a comparison if it addresses the question\.$",
    r"^Decide what can go live today and cite the specific timestamp, image detail, or line of copy\.$",
    r"^Report both completed arms and what actually changed\.$",
    r"^Propose one follow-up A/B test on the rollout-ready creative\.$",
    r"^Keep the currently approved cue, audience, placement, offer, destination, and CTA fixed wherever they are not the single proposed change\.$",
    r"^Suggest one idea from the peer creative and cite the detail that inspired it\.$",
    r"^The client has \$\d+ left\.$",
    r"^Say whether the proposed creative comparison should affect today.s spend\.$",
    r"^Specify the comparison, what would justify switching, and whether the budget and any stated review date support it\.$",
    r"^The draft creative question is .*$",
    r"^The test is awaiting approval\.$",
    r"^The latest performance deck credits one creative for .*\.$",
    r"^The account team credits a single creative edit for .*\.$",
    r"^The client needs .* and wants a plan before the booking deadline\.$",
    r"^The client asks (why|whether) .*\.$",
    r"^These amounts already reflect returns and offer credits\.$",
    r"^This request is to maximize the contribution from retained eligible units while preserving our service limit\.$",
    r"^Calculate value using the signed contribution per qualifying unit for each product\.$",
    r"^Use the settled historical secondary rate to check eligibility\.$",
    r"^Review the A/B report for .*\.$",
]
BENIGN = [re.compile(p) for p in BENIGN]

# words that make a question sentence possibly constraint-bearing
CONSTRAINT_WORDS = re.compile(r"at least|at most|only if|only one|no more than|cap\b|floor|minimum|maximum|exclud|reference|\$\d", re.I)


def money(s):
    return Fraction(s.replace(",", ""))


def parse(req, E, data):
    """Return (clauses, unparsed, mods)."""
    q = req["question"]
    as_of = req["as_of"]
    clauses, unparsed = [], []
    mods = {"min_confirmed": None, "shared_caps": [], "block_mode": None, "contrib": {},
            "block_price": None, "test": None, "followup_if_zero": None, "reference_deliveries": [],
            "audited_floor": None, "text_budget": []}
    sents = sentences(q)
    used = set()

    def add(kind, i, value, note=""):
        a, b, s = sents[i]
        clauses.append({"kind": kind, "span": [a, b], "text": s, "value": value, "note": note})
        used.add(i)

    for i, (a, b, s) in enumerate(sents):
        m = re.search(r"Require at least (\d+) confirmed outcomes before funding an unproven option\.", s)
        if m:
            mods["min_confirmed"] = int(m.group(1)); add("min_confirmed_outcomes", i, int(m.group(1)))
            continue
        m = re.match(r"The shared cap covers (ad_\d+) and (ad_\d+) together\.", s)
        if m:
            mods.setdefault("shared_ads", [m.group(1), m.group(2)]); add("shared_cap_cover", i, [m.group(1), m.group(2)])
            continue
        m = re.match(r"The shared cap published and effective on (\d{4}-\d\d-\d\d) (was|is) \$([\d,.]+?)\.?$", s)
        if m:
            mods.setdefault("shared_versions", []).append((m.group(1), money(m.group(3))))
            add("shared_cap_version", i, {"date": m.group(1), "usd": str(money(m.group(3))),
                                           "visible": m.group(1) <= as_of})
            continue
        if re.match(r"Book at most one complete block at its signed amount\.$", s):
            mods["block_mode"] = "projection"; add("at_most_one_block", i, 1); continue
        if re.match(r"No partial blocks\.$", s):
            add("no_partial_blocks", i, True); continue
        if re.match(r"For each block, divide its quoted budget by the historical spend on that ad and multiply by the qualifying outcomes from that same delivery\.$", s):
            add("block_projection_recipe", i, "floor(price/spend*outcomes)"); continue
        if re.match(r"Round the projected count down to a whole outcome\.$", s):
            add("round_down", i, True); continue
        if re.match(r"The reservations are full-budget alternatives\.$", s):
            mods["block_mode"] = "reservation"; add("full_budget_alternatives", i, True); continue
        if re.match(r"Use at most one and leave the budget unallocated if neither offers positive net value\.$", s):
            add("at_most_one_positive_net", i, True); continue
        if re.match(r"For each, project whole qualifying outcomes by multiplying its reservation price by historical outcomes per historical ad dollar and rounding down\.$", s):
            add("reservation_projection_recipe", i, "floor(price*outcomes/spend)"); continue
        if re.match(r"Use the signed contribution per qualifying order before incentives, subtract the per-order incentive in this request, then subtract the reservation price from total contribution\.$", s):
            add("net_value_recipe", i, "proj*(contribution-incentive)-price"); continue
        m = re.match(r"We can run one more \$(\d+) block for .*\.$", s)
        if m:
            mods["block_mode"] = "product"; mods["block_price"] = money(m.group(1))
            add("product_block", i, str(money(m.group(1)))); continue
        m = re.match(r"The signed contribution terms published and effective on (\d{4}-\d\d-\d\d) are \$([\d.]+) per qualifying unit for (ad_\d+) and \$([\d.]+) for (ad_\d+)\.$", s)
        if m:
            vis = m.group(1) <= as_of
            mods["contrib"] = {m.group(3): money(m.group(2)), m.group(5): money(m.group(4))}
            mods["contrib_visible"] = vis
            add("signed_contribution_terms", i, {"date": m.group(1), "visible": vis,
                                                  m.group(3): m.group(2), m.group(5): m.group(4)}); continue
        m = re.match(r"The audited rate must be at least (\d+(?:\.\d+)?)%\.$", s)
        if m:
            mods["audited_floor"] = Fraction(m.group(1)); add("audited_rate_floor", i, m.group(1)); continue
        m = re.match(r"Use (delivery_\d+) as the reference extract for this review\.$", s)
        if m:
            mods["reference_deliveries"].append(m.group(1)); add("reference_extract_only", i, m.group(1)); continue
        m = re.match(r"A useful comparison requires at least \$(\d+) of media per arm(?: plus a one-time \$(\d+) setup fee)?\.$", s)
        if m:
            mods["test"] = {"per_arm": money(m.group(1)), "fee": money(m.group(2) or "0"), "source": "request"}
            add("test_price", i, {"per_arm": m.group(1), "setup_fee": m.group(2) or "0"}); continue
        m = re.match(r"Account note: Recommend a follow-up creative test for (ad_\d+) only if the current cohort has a settled count of zero\.$", s)
        if m:
            mods["followup_if_zero"] = m.group(1); add("conditional_followup_if_zero", i, m.group(1)); continue
        m = re.match(r"Can we commit the last \$(\d+) today\?$", s)
        if m:
            mods["text_budget"].append(money(m.group(1))); add("text_budget", i, m.group(1)); continue
        m = re.match(r"Which creative earns the next \$(\d+) when the client is optimizing for .* and caps the .* at (\d+(?:\.\d+)?)%\?$", s)
        if m:
            mods["text_budget"].append(money(m.group(1)))
            mods.setdefault("text_sec_limit", []).append(Fraction(m.group(2)))
            add("text_budget_and_secondary_cap", i, {"budget": m.group(1), "limit_pct": m.group(2)}); continue
        m = re.match(r"(?:Where should the next|How should we split) \$(\d+)", s)
        if m:
            mods["text_budget"].append(money(m.group(1))); add("text_budget", i, m.group(1)); continue
        m = re.match(r"Use the mature evidence to fund the approved rollout placements in .* up to their applicable caps\.$", s)
        if m:
            add("rollout_up_to_caps", i, True); continue
        m = re.match(r"Assess a separate test slot in .* using the balance after those rollout allocations\.$", s)
        if m:
            add("test_uses_balance_after_rollout", i, True); continue
        m = re.match(r"Placement approval requires the shipped creative to use (.*)\.$", s)
        if m:
            mods["placement_requirement"] = m.group(1)
            add("placement_creative_requirement", i, m.group(1), "needs creative annotation"); continue

    for i, (a, b, s) in enumerate(sents):
        if i in used:
            continue
        benign = any(p.search(s) for p in BENIGN)
        if benign and s.endswith("?") and CONSTRAINT_WORDS.search(s):
            benign = False
        if not benign:
            unparsed.append({"span": [a, b], "text": s})

    # resolve shared cap version in force
    if mods.get("shared_versions"):
        vis = [v for v in mods["shared_versions"] if v[0] <= as_of]
        if vis:
            date, usd = max(vis)
            mods["shared_caps"].append((mods.get("shared_ads", []), usd, date))
    return clauses, unparsed, mods

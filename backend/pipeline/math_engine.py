from __future__ import annotations

import statistics
from typing import Optional

from config import DEFAULT_TAX_RATE
from schemas import Analysis, Comp, NoticeInput, SubjectProperty, Value


def _as_positive_float(val: Value) -> Optional[float]:
    if isinstance(val.value, (int, float)) and val.value > 0:
        return float(val.value)
    return None


def compute_math(
    subject: SubjectProperty,
    comps: list[Comp],
    notice: Optional[NoticeInput] = None,
    tax_rate_input: Optional[float] = None,
) -> tuple[list[Comp], Analysis]:
    """Pure-Python deterministic math engine for SLEDGE. Never calls an LLM."""
    updated_comps: list[Comp] = []
    valid_all: list[Comp] = []
    valid_strong: list[Comp] = []

    for comp in comps:
        price_num = _as_positive_float(comp.price)
        if price_num is not None and comp.sqft > 0:
            ppsf = round(price_num / comp.sqft, 2)
            updated = comp.model_copy(update={"price_per_sqft": ppsf})
            updated_comps.append(updated)
            valid_all.append(updated)
            if not updated.weak:
                valid_strong.append(updated)
        else:
            updated_comps.append(comp.model_copy(update={"price_per_sqft": 0.0}))

    # Prefer verified non-weak comps when at least 3 exist; otherwise use all valid comps
    median_pool = valid_strong if len(valid_strong) >= 3 else valid_all
    if median_pool:
        ppsf_values = sorted(c.price_per_sqft for c in median_pool)
        median_ppsf = round(statistics.median(ppsf_values), 2)
        weak_in_pool = sum(1 for c in median_pool if c.weak)
        if median_pool is valid_strong and len(valid_strong) != len(valid_all):
            pool_label = f"Computed from {len(median_pool)} non-weak comparable sales"
        elif weak_in_pool > 0:
            pool_label = (
                f"Computed from {len(median_pool)} comparable sales "
                f"(including {weak_in_pool} flagged as weak; fewer than 3 strong comps)"
            )
        else:
            pool_label = f"Computed from {len(median_pool)} verified comparable sales"
        median_value = Value.calculated(
            value=median_ppsf,
            formula=f"median([{', '.join(f'{v:.2f}' for v in ppsf_values)}]) = {median_ppsf:.2f}",
            note=pool_label,
        )
    else:
        median_ppsf = None
        median_value = Value.not_found("No valid comparable sales with verified price and sqft")

    subject_sqft = _as_positive_float(subject.sqft)
    if median_ppsf is not None and subject_sqft is not None:
        indicated = round(median_ppsf * subject_sqft, 2)
        indicated_value = Value.calculated(
            value=indicated,
            formula=f"{median_ppsf:.2f} * {subject_sqft:g} = {indicated:.2f}",
        )
    else:
        indicated = None
        indicated_value = Value.not_found("Missing median $/sqft or subject sqft")

    # Proposed value: notice.proposed_market_value, else subject.tcad_market_value
    if notice and notice.proposed_market_value is not None and notice.proposed_market_value > 0:
        proposed = round(float(notice.proposed_market_value), 2)
        proposed_value = Value.user_provided(
            value=proposed,
            note="Proposed market value from user appraisal notice",
        )
    elif _as_positive_float(subject.tcad_market_value) is not None:
        proposed = round(float(subject.tcad_market_value.value), 2)
        proposed_value = Value(
            value=proposed,
            tag=subject.tcad_market_value.tag,
            source_url=subject.tcad_market_value.source_url,
            formula=None,
            note="From TCAD proposed market value",
        )
    else:
        proposed = None
        proposed_value = Value.not_found("Proposed market value not found")

    # Requested value: min(indicated_value, proposed_value)
    if indicated is not None and proposed is not None:
        requested = round(min(indicated, proposed), 2)
        requested_value = Value.calculated(
            value=requested,
            formula=f"min({indicated:.2f}, {proposed:.2f}) = {requested:.2f}",
        )
    elif indicated is not None:
        requested = indicated
        requested_value = Value.calculated(
            value=requested,
            formula=f"indicated_value = {indicated:.2f}",
            note="Proposed value not found; using indicated market value",
        )
    else:
        requested = None
        requested_value = Value.not_found("Cannot calculate requested value without indicated value")

    # Tax rate
    if tax_rate_input is not None and tax_rate_input > 0:
        rate = float(tax_rate_input)
        tax_rate_value = Value.user_provided(
            value=rate,
            note="User-provided combined property tax rate",
        )
    else:
        rate = DEFAULT_TAX_RATE
        tax_rate_value = Value.assumed(
            value=rate,
            note="Default Travis County combined property tax rate (2.0%)",
        )

    # Estimated annual savings & worth_filing
    if proposed is not None and requested is not None:
        savings = round(max(0.0, (proposed - requested) * rate), 2)
        est_annual_savings = Value.calculated(
            value=savings,
            formula=f"({proposed:.2f} - {requested:.2f}) * {rate:g} = {savings:.2f}",
        )
        worth_filing = savings > 0
    else:
        est_annual_savings = Value.not_found(
            "Cannot calculate estimated annual savings without proposed and requested values"
        )
        worth_filing = False

    # Homestead 10% cap check
    homestead = bool(notice and notice.homestead)
    proposed_appraised: Optional[float] = None
    if notice and notice.proposed_appraised_value is not None and notice.proposed_appraised_value > 0:
        proposed_appraised = float(notice.proposed_appraised_value)
    elif _as_positive_float(subject.tcad_appraised_value) is not None:
        proposed_appraised = float(subject.tcad_appraised_value.value)

    last_year_appraised = (
        float(notice.last_year_appraised_value)
        if notice and notice.last_year_appraised_value is not None and notice.last_year_appraised_value > 0
        else None
    )

    homestead_cap_flag = False
    homestead_cap_note: Optional[str] = None
    if (
        homestead
        and proposed_appraised is not None
        and last_year_appraised is not None
        and proposed_appraised > 1.10 * last_year_appraised
    ):
        cap_limit = round(1.10 * last_year_appraised, 2)
        homestead_cap_flag = True
        homestead_cap_note = (
            f"Proposed appraised value (${proposed_appraised:,.2f}) exceeds 110% of last year's "
            f"appraised value (${last_year_appraised:,.2f} x 1.10 = ${cap_limit:,.2f}). "
            f"Verify Texas Tax Code Sec. 23.23 homestead cap application with TCAD."
        )

    analysis = Analysis(
        gap_percent=round(100 * (proposed - requested) / proposed, 2)
        if proposed and requested is not None else None,
        median_price_per_sqft=median_value,
        indicated_value=indicated_value,
        proposed_value=proposed_value,
        requested_value=requested_value,
        tax_rate=tax_rate_value,
        est_annual_savings=est_annual_savings,
        worth_filing=worth_filing,
        homestead_cap_flag=homestead_cap_flag,
        homestead_cap_note=homestead_cap_note,
    )
    return updated_comps, analysis

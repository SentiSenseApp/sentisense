"""Type-checker probe for estimate rows (checked by tests/test_typecheck_probes.py, not run).

A caller who casts an estimates result to the exported ``AnalystEstimates`` must be able to
read every key the docs list for a forward estimate row without a type-checker error.
"""

from typing import List, Mapping, Optional, Sequence, cast

from sentisense import AnalystEstimate, AnalystEstimates, SentiSenseClient


def read_every_documented_key(client: SentiSenseClient) -> None:
    data = cast(AnalystEstimates, client.get_analyst_estimates("AAPL").data)
    row: AnalystEstimate = data["estimates"][0]
    # The annotations the changelog suggests for the whole list both type-check.
    as_rows: List[AnalystEstimate] = data["estimates"]
    as_mappings: Sequence[Mapping[str, object]] = data["estimates"]

    period_label: Optional[str] = row["periodLabel"]
    period_type: Optional[str] = row["periodType"]
    fiscal_period_end: Optional[str] = row["fiscalPeriodEnd"]
    fiscal_quarter: Optional[str] = row["fiscalQuarter"]
    calendar_period: Optional[str] = row["calendarPeriod"]
    estimate_low: Optional[float] = row["estimateLow"]
    estimate_mean: Optional[float] = row["estimateMean"]
    estimate_high: Optional[float] = row["estimateHigh"]
    analysts: Optional[int] = row["numberOfAnalysts"]
    revenue_low: Optional[float] = row["revenueLow"]
    revenue_mean: Optional[float] = row["revenueMean"]
    revenue_high: Optional[float] = row["revenueHigh"]
    revenue_analysts: Optional[int] = row["numberOfAnalystsRevenue"]

    print(period_label, period_type, fiscal_period_end, fiscal_quarter, calendar_period,
          estimate_low, estimate_mean, estimate_high, analysts, revenue_low, revenue_mean,
          revenue_high, revenue_analysts, row.get("revenueMean"), as_rows, as_mappings)

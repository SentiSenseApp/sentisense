"""Type-checker probe for metric mean-by and baselines (checked by tests/test_typecheck_probes.py, not run).

A typed caller reads the mean-by dict and the baseline keys without a cast, and the declared
value types flow into its own annotations.
"""

from typing import Dict, List, Optional

from sentisense import MetricBaseline, MetricBaselineDay, MetricBaselineWeek, SentiSenseClient


def read_mean_by_and_baselines(client: SentiSenseClient) -> None:
    by_source: Dict[str, float] = client.get_metrics_mean_by("AAPL", "sentiment", "source")
    weighted: Dict[str, float] = client.get_metrics_mean_by(
        "AAPL", "sentiment", "publisher", start_time=0, end_time=1, weighting="mentions"
    )
    result = client.get_metrics_baselines("AAPL", "mentions")
    available: List[str] = result["availableBaselines"]
    show: bool = result["showByDefault"]
    historical: MetricBaseline = result["baselines"]["HISTORICAL_WEEKLY"]
    peer_group: Optional[str] = historical["peerGroup"]
    weeks: List[MetricBaselineWeek] = historical["weeklyData"]
    average: float = weeks[0]["averageValue"]
    days: List[MetricBaselineDay] = weeks[0]["dailyData"]
    value: float = days[0]["baselineValue"]
    reliable: bool = days[0]["hasReliableData"]
    print(by_source, weighted, available, show, peer_group, average, value, reliable)

"""
query_engine.py
----------------
Translates a resolved SearchContext into actual data operations against
CrimeDataStore. This is the ONLY place that touches `pandas` directly for
answering officer queries -- everything upstream (NLU, memory,
clarification) works with plain Python values, and everything downstream
(response formatting) works with the structures returned here.

Every function returns either real rows from the dataset or an explicit
"empty" result. Nothing here fabricates a record.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd
import numpy as np

from data.data_loader import CrimeDataStore


@dataclass
class QueryResult:
    rows: pd.DataFrame
    total_count: int
    filters_applied: dict


def search(store: CrimeDataStore, filters: dict) -> QueryResult:
    rows = store.query(filters)
    return QueryResult(rows=rows, total_count=len(rows), filters_applied=filters)


def analytics(store: CrimeDataStore, filters: dict) -> dict:
    rows = store.query(filters)
    by_type = rows["Type"].value_counts().to_dict()
    by_station = rows["Police Station"].value_counts().to_dict()
    by_year = rows["Year"].value_counts().sort_index().to_dict()
    return {
        "total": len(rows),
        "by_type": by_type,
        "by_station": by_station,
        "by_year": by_year,
    }


def trends(store: CrimeDataStore, filters: dict) -> dict:
    rows = store.query(filters)
    yearly = rows.groupby("Year").size().sort_index()
    trend_points = yearly.to_dict()
    direction = "insufficient data"
    if len(yearly) >= 2:
        # Use the slope of a linear fit across the whole series rather than
        # just comparing the first and last year -- a series that spikes in
        # the middle and returns to its starting value would otherwise be
        # reported as "stable" even though activity clearly fluctuated.
        years = yearly.index.to_numpy(dtype=float)
        counts = yearly.to_numpy(dtype=float)
        slope = np.polyfit(years, counts, 1)[0]
        # Threshold the slope relative to the average count so "stable" still
        # means "roughly flat", not merely "the exact same start/end value".
        mean_count = counts.mean() or 1.0
        relative_slope = slope / mean_count
        if relative_slope > 0.05:
            direction = "increasing"
        elif relative_slope < -0.05:
            direction = "decreasing"
        else:
            direction = "stable"
    return {"points": trend_points, "direction": direction, "total": len(rows)}


def hotspots(store: CrimeDataStore, filters: dict, top_n: int = 5) -> list[tuple[str, int]]:
    rows = store.query(filters)
    counts = rows["Police Station"].value_counts().head(top_n)
    return list(counts.items())


def compare(store: CrimeDataStore, filter_sets: list[dict]) -> list[dict]:
    results = []
    for f in filter_sets:
        rows = store.query(f)
        results.append({"filters": f, "count": len(rows)})
    return results


def find_similar(store: CrimeDataStore, case_id: str, max_results: int = 5) -> pd.DataFrame:
    base = store.query({"case_id": case_id})
    if base.empty:
        return base
    record = base.iloc[0]
    similar = store.query({
        "crime_type": record["Type"],
        "police_station": record["Police Station"],
    })
    similar = similar[similar["Case_ID"] != case_id]
    return similar.head(max_results)


def get_case(store: CrimeDataStore, case_id: str) -> Optional[pd.Series]:
    rows = store.query({"case_id": case_id})
    return rows.iloc[0] if not rows.empty else None

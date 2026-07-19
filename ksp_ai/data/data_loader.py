"""
data_loader.py
--------------
Loads the crime records dataset and exposes it as a clean, query-ready
pandas DataFrame plus the controlled vocabularies (police stations, crime
types, years) that the NLU layer needs for entity extraction and spell
correction.

This module represents the "backend data source" boundary. In a real KSP
deployment this file would be replaced by an API client that calls the
actual Crime Records Management System (CCTNS / eFIR backend). Every other
module in this project talks to the data only through `CrimeDataStore`, so
swapping this file for a real API client requires no changes anywhere else.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, date, time
from typing import Optional

import pandas as pd

DATA_PATH = os.path.join(os.path.dirname(__file__), "South Crime Details.xlsx")


def normalize_station(name: str | None) -> str:
    """Normalize police station names for consistent comparison across pipelines."""
    if name is None or (isinstance(name, float) and pd.isna(name)):
        return ""
    return str(name).strip().casefold()


def _parse_date_cell(value) -> Optional[date]:
    """Dataset stores dates inconsistently (some as Excel datetimes, some as
    'DD/MM/YYYY' strings, and a handful as corrupt values). Normalize all of
    them to a Python `date`, or None if unparseable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _parse_time_cell(value) -> Optional[time]:
    if value is None:
        return None
    if isinstance(value, time):
        return value
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, str):
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                return datetime.strptime(value.strip(), fmt).time()
            except ValueError:
                continue
    return None


@dataclass
class Vocabulary:
    """Controlled vocabularies mined from the dataset. Used by the entity
    extractor for exact + fuzzy matching, so the assistant only ever
    recognizes values that actually exist in the data (never invents a
    police station or crime type that isn't real)."""

    police_stations: list = field(default_factory=list)
    crime_types: list = field(default_factory=list)
    years: list = field(default_factory=list)


class CrimeDataStore:
    """In-memory, read-only view over the crime dataset.

    Responsibilities:
      - Load and clean the raw spreadsheet once.
      - Expose controlled vocabularies for entity extraction.
      - Provide a single `query()` method that the query_engine uses to
        filter records. No other module touches the raw file.
    """

    def __init__(self, path: str = DATA_PATH):
        self.path = path
        self.df: pd.DataFrame = self._load()
        self.vocab: Vocabulary = self._build_vocab()

    def _load(self) -> pd.DataFrame:
        raw = pd.read_excel(self.path, sheet_name=0)
        raw = raw[["Police Station", "Year", "Type", "Date", "Time", "Place",
                   "Latitude", "Longitude"]].copy()
        raw = raw.dropna(subset=["Police Station", "Type"])

        raw["Police Station"] = raw["Police Station"].astype(str).str.strip()
        raw["Type"] = raw["Type"].astype(str).str.strip()
        raw["Date_parsed"] = raw["Date"].apply(_parse_date_cell)
        raw["Time_parsed"] = raw["Time"].apply(_parse_time_cell)
        raw["Year"] = pd.to_numeric(raw["Year"], errors="coerce").astype("Int64")

        # A synthetic, stable FIR-style case ID so the assistant can refer to
        # a specific record deterministically across turns
        # (e.g. "summarize the first FIR" -> "summarize KSP/SB/2017/00042").
        raw = raw.reset_index(drop=True)
        raw["Case_ID"] = [
            f"KSP/SB/{int(y) if pd.notna(y) else 'NA'}/{idx:05d}"
            for idx, y in zip(raw.index, raw["Year"])
        ]
        return raw

    def _build_vocab(self) -> Vocabulary:
        stations = sorted(self.df["Police Station"].dropna().unique().tolist())
        types = sorted(self.df["Type"].dropna().unique().tolist())
        years = sorted(int(y) for y in self.df["Year"].dropna().unique().tolist())
        return Vocabulary(police_stations=stations, crime_types=types, years=years)

    def query(self, filters: dict) -> pd.DataFrame:
        """Filter the dataset. `filters` keys map directly to slot names used
        throughout the pipeline: police_station, crime_type, year,
        date_from, date_to, place_contains, case_id.

        Returns a DataFrame (possibly empty). An empty result is a normal,
        expected outcome -- callers must render it as
        "No matching records were found," never as an error or as invented data.
        """
        result = self.df

        if filters.get("police_station"):
            needle = normalize_station(filters["police_station"])
            result = result[
                result["Police Station"].map(normalize_station) == needle
            ]
        if filters.get("crime_type"):
            result = result[result["Type"] == filters["crime_type"]]
        if filters.get("year"):
            result = result[result["Year"] == filters["year"]]
        if filters.get("date_from"):
            result = result[result["Date_parsed"].notna() &
                             (result["Date_parsed"] >= filters["date_from"])]
        if filters.get("date_to"):
            result = result[result["Date_parsed"].notna() &
                             (result["Date_parsed"] <= filters["date_to"])]
        if filters.get("place_contains"):
            needle = filters["place_contains"].lower()
            result = result[result["Place"].astype(str).str.lower().str.contains(needle, na=False)]
        if filters.get("case_id"):
            result = result[result["Case_ID"] == filters["case_id"]]

        return result.sort_values(by=["Date_parsed"], ascending=False, na_position="last")


if __name__ == "__main__":
    store = CrimeDataStore()
    print("Rows loaded:", len(store.df))
    print("Police stations:", store.vocab.police_stations)
    print("Crime types:", store.vocab.crime_types)
    print("Years:", store.vocab.years)

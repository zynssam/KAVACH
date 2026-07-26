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

from data.db import db_exists, get_connection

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
    # Every (police_station, crime_type, year) triple that actually occurs
    # in the dataset. Lets a UI cross-filter its dropdowns (e.g. narrow the
    # crime-type list to what's actually recorded at the selected station)
    # instead of offering combinations that are guaranteed to return zero
    # results.
    combinations: list = field(default_factory=list)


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
        if db_exists():
            return self._load_from_sqlite()
        return self._load_from_excel()

    def _load_from_sqlite(self) -> pd.DataFrame:
        """Primary data path post-migration: SELECT * FROM crime_records.

        crime_records already holds fully cleaned + geocoded rows (see
        scripts/migrate_to_sqlite.py), so unlike _load_from_excel() there's
        no parsing/coercion to do here -- just type restoration, since
        SQLite has no native date/time types.
        """
        conn = get_connection()
        try:
            raw = pd.read_sql_query("SELECT * FROM crime_records", conn)
        finally:
            conn.close()

        raw["Date_parsed"] = pd.to_datetime(raw["Date_parsed"], errors="coerce").dt.date
        raw["Time_parsed"] = pd.to_datetime(raw["Time_parsed"], errors="coerce", format="%H:%M:%S.%f").dt.time
        raw["Year"] = pd.to_numeric(raw["Year"], errors="coerce").astype("Int64")
        raw["Latitude"] = pd.to_numeric(raw["Latitude"], errors="coerce")
        raw["Longitude"] = pd.to_numeric(raw["Longitude"], errors="coerce")

        dupes = raw["Case_ID"][raw["Case_ID"].duplicated()]
        if not dupes.empty:
            raise ValueError(
                f"Duplicate Case_ID values found in crime_records: {sorted(set(dupes))[:5]}"
            )
        return raw

    def _load_from_excel(self) -> pd.DataFrame:
        """Fallback path used only before scripts/migrate_to_sqlite.py has
        ever been run (i.e. data/kavach.db doesn't exist yet). Once the
        migration has run, _load_from_sqlite() above is always used instead."""
        raw = pd.read_excel(self.path, sheet_name=0)
        raw = raw[["Police Station", "Year", "Type", "Date", "Time", "Place",
                   "Latitude", "Longitude"]].copy()
        raw = raw.dropna(subset=["Police Station", "Type"])

        raw["Police Station"] = raw["Police Station"].astype(str).str.strip()
        raw["Type"] = raw["Type"].astype(str).str.strip()
        raw["Date_parsed"] = raw["Date"].apply(_parse_date_cell)
        raw["Time_parsed"] = raw["Time"].apply(_parse_time_cell)
        raw["Year"] = pd.to_numeric(raw["Year"], errors="coerce").astype("Int64")

        # Coerce coordinates to numeric centrally. The source spreadsheet mixes
        # plain floats with malformed strings (e.g. a stray trailing degree
        # symbol like "12.887372\u00b0"), which previously survived dropna()
        # (not NaN, just a non-numeric string) and crashed downstream
        # consumers such as /api/v1/analytics/heatmap on float(...) conversion.
        # Coercing here means every consumer of this DataFrame sees clean
        # floats or NaN, consistently.
        raw["Latitude"] = pd.to_numeric(raw["Latitude"], errors="coerce")
        raw["Longitude"] = pd.to_numeric(raw["Longitude"], errors="coerce")

        # A synthetic, stable FIR-style case ID so the assistant can refer to
        # a specific record deterministically across turns
        # (e.g. "summarize the first FIR" -> "summarize KSP/SB/2017/00042").
        raw = raw.reset_index(drop=True)
        raw["Case_ID"] = [
            f"KSP/SB/{int(y) if pd.notna(y) else 'NA'}/{idx:05d}"
            for idx, y in zip(raw.index, raw["Year"])
        ]
        dupes = raw["Case_ID"][raw["Case_ID"].duplicated()]
        if not dupes.empty:
            raise ValueError(
                f"Duplicate Case_ID values generated during load: {sorted(set(dupes))[:5]}"
            )
        return raw

    def _build_vocab(self) -> Vocabulary:
        stations = sorted(self.df["Police Station"].dropna().unique().tolist())
        types = sorted(self.df["Type"].dropna().unique().tolist())
        years = sorted(int(y) for y in self.df["Year"].dropna().unique().tolist())

        combo_df = self.df[["Police Station", "Type", "Year"]].dropna().drop_duplicates()
        combinations = [
            {"police_station": row["Police Station"], "crime_type": row["Type"], "year": int(row["Year"])}
            for _, row in combo_df.iterrows()
        ]

        return Vocabulary(police_stations=stations, crime_types=types, years=years,
                           combinations=combinations)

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
            needle = filters["crime_type"].strip().lower()
            result = result[result["Type"].str.lower() == needle]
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

        ascending = str(filters.get("sort", "latest")).strip().lower() in ("oldest", "ascending", "earliest")
        return result.sort_values(by=["Date_parsed"], ascending=ascending, na_position="last")


if __name__ == "__main__":
    store = CrimeDataStore()
    print("Rows loaded:", len(store.df))
    print("Police stations:", store.vocab.police_stations)
    print("Crime types:", store.vocab.crime_types)
    print("Years:", store.vocab.years)
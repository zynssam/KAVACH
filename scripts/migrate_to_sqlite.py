"""
migrate_to_sqlite.py
---------------------
One-time (or re-run-whenever-the-source-spreadsheet-changes) migration that
consolidates the project's two separate data paths --

  - ksp_ai/data/South Crime Details.xlsx   (parsed fresh by CrimeDataStore)
  - geo_intelligence/data/fir_geocoded.csv (a derived cache built by GeoCleaner)

-- into a single SQLite database file, data/kavach.db, that becomes the sole
source of truth for the whole application.

Produces two tables:
  - crime_records:      one row per FIR, fully cleaned + geocoded
                         (Case_ID, Police Station, Year, Type, Date_parsed,
                         Time_parsed, Place, Latitude, Longitude,
                         geocode_source)
  - station_centroids:  one row per police station (station_key, station_name,
                         latitude, longitude)

This script deliberately reuses CrimeDataStore (ksp_ai/data/data_loader.py)
and GeoCleaner (geo_intelligence/geo_cleaner.py) for the actual
parsing/cleaning/geocoding logic rather than re-implementing it, so the
migrated data is guaranteed identical to what the app already produces at
request time, and any future bugfix to that parsing logic only has to be
made in one place.

Run with:
    python scripts/migrate_to_sqlite.py
"""

from __future__ import annotations

import os
import sys
import sqlite3

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
KSP_AI_DIR = os.path.join(PROJECT_ROOT, "ksp_ai")
GEO_DIR = os.path.join(PROJECT_ROOT, "geo_intelligence")
for p in (PROJECT_ROOT, KSP_AI_DIR, GEO_DIR):
    if p not in sys.path:
        sys.path.append(p)

from data.data_loader import CrimeDataStore  # noqa: E402
from geo_cleaner import GeoCleaner, STATION_CENTROIDS, normalize_station  # noqa: E402
from data.db import DB_DIR, DB_PATH  # noqa: E402


def build_dataframe():
    """Cleaned + geocoded FIR records, one row per case."""
    store = CrimeDataStore()
    # force_refresh=True: migration should always regenerate from the
    # current source spreadsheet, never reuse a stale on-disk CSV cache.
    df = GeoCleaner.get_cleaned_data(store=store, force_refresh=True)
    keep_cols = [
        "Case_ID", "Police Station", "Year", "Type",
        "Date_parsed", "Time_parsed", "Place",
        "Latitude", "Longitude", "geocode_source",
    ]
    return df[keep_cols].copy()


def write_sqlite(df) -> None:
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        # crime_records
        df.to_sql("crime_records", conn, if_exists="replace", index=False)

        # station_centroids
        conn.execute("DROP TABLE IF EXISTS station_centroids")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS station_centroids (
                station_key   TEXT PRIMARY KEY,
                station_name  TEXT NOT NULL,
                latitude      REAL NOT NULL,
                longitude     REAL NOT NULL
            )
            """
        )
        conn.execute("DELETE FROM station_centroids")
        rows = [
            (normalize_station(name), name, coords["Latitude"], coords["Longitude"])
            for name, coords in STATION_CENTROIDS.items()
        ]
        conn.executemany(
            "INSERT INTO station_centroids (station_key, station_name, latitude, longitude) "
            "VALUES (?, ?, ?, ?)",
            rows,
        )

        # Indexes matching the lookups the app actually performs
        conn.execute('CREATE INDEX IF NOT EXISTS idx_case_id ON crime_records ("Case_ID")')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_station ON crime_records ("Police Station")')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_year ON crime_records ("Year")')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_type ON crime_records ("Type")')

        conn.commit()
        print(f"Wrote {len(df)} rows to {DB_PATH} (table crime_records)")
        print(f"Wrote {len(rows)} rows to {DB_PATH} (table station_centroids)")
    finally:
        conn.close()


def main():
    df = build_dataframe()
    write_sqlite(df)


if __name__ == "__main__":
    main()

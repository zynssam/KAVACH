import os
import sys
import logging
import pandas as pd
import numpy as np

# Setup paths so we can import ksp_ai modules correctly
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
ksp_ai_dir = os.path.join(project_root, "ksp_ai")
if current_dir not in sys.path:
    sys.path.append(current_dir)
if project_root not in sys.path:
    sys.path.append(project_root)
if ksp_ai_dir not in sys.path:
    sys.path.append(ksp_ai_dir)

from data.data_loader import CrimeDataStore, normalize_station
from data.db import db_exists, get_connection, db_mtime

logger = logging.getLogger("ksp-backend.geo")

# Centroids calculated using mean non-null valid coordinates in the dataset.
# This hardcoded dict is now only the *fallback* used before
# scripts/migrate_to_sqlite.py has ever been run; once data/kavach.db
# exists, _load_station_centroids() below reads from its
# station_centroids table instead, which is the authoritative source
# post-migration.
STATION_CENTROIDS = {
    'Banashankari': {'Latitude': 12.902406, 'Longitude': 77.559318},
    'Basavanagudi': {'Latitude': 12.905492, 'Longitude': 77.565176},
    'C K Achuktu': {'Latitude': 12.919137, 'Longitude': 77.570836},
    'Girinagar': {'Latitude': 12.905981, 'Longitude': 77.580369},
    'Hanumantha Nagar': {'Latitude': 12.926135, 'Longitude': 77.578791},
    'J P Nagar': {'Latitude': 12.892144, 'Longitude': 77.561994},
    'Jayanagar': {'Latitude': 12.926434, 'Longitude': 77.555684},
    'K G Nagar': {'Latitude': 12.816479, 'Longitude': 77.535537},
    'K S Layout': {'Latitude': 12.908352, 'Longitude': 77.560554},
    'Konanakunte': {'Latitude': 12.905798, 'Longitude': 77.567087},
    'Puttenahalli': {'Latitude': 12.935945, 'Longitude': 77.563896},
    'Shankarapua': {'Latitude': 12.911551, 'Longitude': 77.568599},
    'Siddapura': {'Latitude': 12.906573, 'Longitude': 77.559501},
    'Subramanyapura': {'Latitude': 12.900076, 'Longitude': 77.563543},
    'Thalaghtappura': {'Latitude': 12.893075, 'Longitude': 77.569902},
    'V V Puram': {'Latitude': 12.879478, 'Longitude': 77.521925}
}


def _load_station_centroids_from_db() -> dict:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT station_key, station_name, latitude, longitude FROM station_centroids"
        ).fetchall()
    finally:
        conn.close()
    return {
        row["station_key"]: {"Latitude": row["latitude"], "Longitude": row["longitude"]}
        for row in rows
    }


def _build_centroid_lookup() -> dict:
    """Normalized lookup: casefolded station name -> centroid coords.

    Reads from kavach.db's station_centroids table when the migrated
    database exists; otherwise falls back to the hardcoded STATION_CENTROIDS
    dict above (pre-migration / fresh checkout).
    """
    if db_exists():
        try:
            return _load_station_centroids_from_db()
        except Exception as e:
            logger.warning("Failed to load station_centroids from DB (%s); falling back to hardcoded dict.", e)
    return {normalize_station(name): coords for name, coords in STATION_CENTROIDS.items()}


# Normalized lookup: casefolded station name -> centroid coords
STATION_CENTROIDS_LOOKUP = _build_centroid_lookup()

DEFAULT_BENGALURU_CENTROID = {'Latitude': 12.971598, 'Longitude': 77.594562}

LAT_MIN, LAT_MAX = 12.5, 13.5
LNG_MIN, LNG_MAX = 77.0, 78.0

DERIVED_DATA_DIR = os.path.join(current_dir, "data")
DERIVED_CSV_PATH = os.path.join(DERIVED_DATA_DIR, "fir_geocoded.csv")


def get_station_centroid(station: str) -> dict:
    """Return centroid coords for a police station, logging when falling back."""
    key = normalize_station(station)
    centroid = STATION_CENTROIDS_LOOKUP.get(key)
    if centroid is not None:
        return centroid

    logger.warning(
        "No centroid for police station %r (normalized=%r); using Bengaluru default.",
        station,
        key,
    )
    return DEFAULT_BENGALURU_CENTROID


def _ensure_year_column(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure Year column exists (needed by geo_query year filters)."""
    if "Year" not in df.columns:
        df["Year"] = pd.to_datetime(df["Date_parsed"], errors="coerce").dt.year
    return df


def _log_station_vocab_check(df: pd.DataFrame) -> None:
    """Cross-check dataset station names against STATION_CENTROIDS keys."""
    dataset_stations = sorted(df["Police Station"].dropna().unique().tolist())
    logger.info("Dataset police stations (%d): %s", len(dataset_stations), dataset_stations)

    # Normalize both sides before comparing -- every other lookup path
    # (get_station_centroid, search_by_station) normalizes via
    # normalize_station() first, so comparing raw strings here produced
    # false-positive "missing centroid" warnings for case differences alone.
    normalized_dataset = {normalize_station(s) for s in dataset_stations}
    centroid_keys = set(STATION_CENTROIDS_LOOKUP.keys())
    missing_in_centroids = [s for s in dataset_stations if normalize_station(s) not in centroid_keys]
    extra_in_centroids = [k for k in centroid_keys if k not in normalized_dataset]

    if missing_in_centroids:
        logger.warning(
            "Stations in dataset missing from STATION_CENTROIDS: %s",
            missing_in_centroids,
        )
    if extra_in_centroids:
        logger.warning(
            "STATION_CENTROIDS keys not in dataset (possible typos): %s",
            extra_in_centroids,
        )


class GeoCleaner:
    _cached_df = None
    # Modification time of the source spreadsheet the cache was built from.
    # Used to detect staleness instead of caching forever for the life of
    # the process.
    _cached_source_mtime = None

    @classmethod
    def _source_mtime(cls, store: CrimeDataStore) -> float | None:
        # Post-migration, the real source of truth is kavach.db, not the
        # Excel file (which _load_from_sqlite() in data_loader.py no longer
        # even reads). Watch the DB's mtime in that case.
        if db_exists():
            return db_mtime()
        try:
            return os.path.getmtime(store.path)
        except OSError:
            return None

    @classmethod
    def get_cleaned_data(cls, store: CrimeDataStore = None, force_refresh: bool = False) -> pd.DataFrame:
        """Returns the cleaned and geocoded dataframe. Uses lazy loading and caching.

        The cache (in-memory and on-disk) is invalidated whenever the source
        spreadsheet's modification time changes, or when force_refresh=True
        (e.g. from an admin "refresh geo data" endpoint/hook).
        """
        if store is None:
            store = CrimeDataStore()

        current_mtime = cls._source_mtime(store)

        if force_refresh:
            cls._cached_df = None
            cls._cached_source_mtime = None
        elif cls._cached_df is not None:
            if cls._cached_source_mtime == current_mtime:
                return cls._cached_df
            logger.info("Source dataset changed (mtime mismatch); invalidating geo cache.")
            cls._cached_df = None
            cls._cached_source_mtime = None

        # Post-migration path: crime_records already holds fully cleaned +
        # geocoded rows (that's exactly what scripts/migrate_to_sqlite.py
        # wrote there using this same class), so there's nothing left to
        # compute -- just read it, and skip the on-disk CSV cache path
        # below entirely.
        if db_exists():
            conn = get_connection()
            try:
                df = pd.read_sql_query("SELECT * FROM crime_records", conn)
            finally:
                conn.close()
            df["Date_parsed"] = pd.to_datetime(df["Date_parsed"], errors="coerce").dt.date
            df = _ensure_year_column(df)
            cls._cached_df = df
            cls._cached_source_mtime = current_mtime
            logger.info("Loaded %d rows from kavach.db (crime_records).", len(df))
            return cls._cached_df

        # If cached file exists and matches the current source mtime, load it directly
        if not force_refresh and os.path.exists(DERIVED_CSV_PATH):
            try:
                cached_mtime = None
                mtime_marker = DERIVED_CSV_PATH + ".mtime"
                if os.path.exists(mtime_marker):
                    with open(mtime_marker) as f:
                        cached_mtime = float(f.read().strip())
                if cached_mtime == current_mtime:
                    cls._cached_df = pd.read_csv(DERIVED_CSV_PATH)
                    cls._cached_df["Date_parsed"] = pd.to_datetime(
                        cls._cached_df["Date_parsed"], errors="coerce"
                    ).dt.date
                    cls._cached_df = _ensure_year_column(cls._cached_df)
                    cls._cached_source_mtime = current_mtime
                    logger.info(
                        "Loaded cached geo dataset from %s (%d rows).",
                        DERIVED_CSV_PATH,
                        len(cls._cached_df),
                    )
                    return cls._cached_df
                else:
                    logger.info("On-disk geo cache is stale relative to source data; regenerating.")
            except Exception as e:
                logger.warning("Failed to load cached geo CSV: %s. Re-generating...", e)

        df = store.df.copy()
        _log_station_vocab_check(df)

        # 1. Convert coordinates to numeric
        df["Latitude_raw"] = pd.to_numeric(df["Latitude"], errors="coerce")
        df["Longitude_raw"] = pd.to_numeric(df["Longitude"], errors="coerce")

        # 2. Cleanup and Fallback logic (vectorized -- avoids a per-row Python
        # loop, which doesn't scale once the dataset grows beyond a few
        # thousand rows).
        lat_raw = df["Latitude_raw"]
        lng_raw = df["Longitude_raw"]
        is_valid = (
            lat_raw.notna() & lng_raw.notna() &
            lat_raw.between(LAT_MIN, LAT_MAX) &
            lng_raw.between(LNG_MIN, LNG_MAX)
        )

        # Precompute a centroid (lat, lng) per unique station once, then map
        # it across all rows instead of calling get_station_centroid() per row.
        unique_stations = df["Police Station"].unique()
        centroid_map = {s: get_station_centroid(s) for s in unique_stations}
        centroid_lat = df["Police Station"].map(lambda s: centroid_map[s]["Latitude"])
        centroid_lng = df["Police Station"].map(lambda s: centroid_map[s]["Longitude"])

        df["Latitude"] = np.where(is_valid, lat_raw, centroid_lat).astype(float)
        df["Longitude"] = np.where(is_valid, lng_raw, centroid_lng).astype(float)
        df["geocode_source"] = np.where(is_valid, "exact", "station_centroid")

        # Clean temporary columns
        df = df.drop(columns=["Latitude_raw", "Longitude_raw"])

        df = _ensure_year_column(df)

        # Persist derived dataset
        try:
            os.makedirs(DERIVED_DATA_DIR, exist_ok=True)
            df.to_csv(DERIVED_CSV_PATH, index=False)
            if current_mtime is not None:
                with open(DERIVED_CSV_PATH + ".mtime", "w") as f:
                    f.write(str(current_mtime))
            logger.info("Saved cleaned geo dataset to %s", DERIVED_CSV_PATH)
        except Exception as e:
            logger.warning("Failed to persist cleaned geo CSV: %s", e)

        cls._cached_df = df
        cls._cached_source_mtime = current_mtime
        return cls._cached_df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = GeoCleaner.get_cleaned_data()
    print("Cleaned shape:", df.shape)
    print("Geocode sources count:\n", df["geocode_source"].value_counts())

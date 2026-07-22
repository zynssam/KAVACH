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

logger = logging.getLogger("ksp-backend.geo")

# Centroids calculated using mean non-null valid coordinates in the dataset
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

# Normalized lookup: casefolded station name -> centroid coords
STATION_CENTROIDS_LOOKUP = {
    normalize_station(name): coords for name, coords in STATION_CENTROIDS.items()
}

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

    centroid_keys = set(STATION_CENTROIDS.keys())
    missing_in_centroids = [s for s in dataset_stations if s not in centroid_keys]
    extra_in_centroids = [s for s in centroid_keys if s not in dataset_stations]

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

    @classmethod
    def get_cleaned_data(cls, store: CrimeDataStore = None) -> pd.DataFrame:
        """Returns the cleaned and geocoded dataframe. Uses lazy loading and caching."""
        if cls._cached_df is not None:
            return cls._cached_df

        # If cached file exists, load it directly
        if os.path.exists(DERIVED_CSV_PATH):
            try:
                cls._cached_df = pd.read_csv(DERIVED_CSV_PATH)
                cls._cached_df["Date_parsed"] = pd.to_datetime(
                    cls._cached_df["Date_parsed"], errors="coerce"
                ).dt.date
                cls._cached_df = _ensure_year_column(cls._cached_df)
                logger.info(
                    "Loaded cached geo dataset from %s (%d rows).",
                    DERIVED_CSV_PATH,
                    len(cls._cached_df),
                )
                return cls._cached_df
            except Exception as e:
                logger.warning("Failed to load cached geo CSV: %s. Re-generating...", e)

        # Otherwise, perform cleaning pipeline
        if store is None:
            store = CrimeDataStore()

        # ksp_ai was migrated to PostgreSQL; CrimeDataStore no longer holds
        # an in-memory ``self.df``. Use the dedicated ``load_all()`` helper
        # that materializes the full table once.
        df = store.load_all()
        _log_station_vocab_check(df)

        # 1. Convert coordinates to numeric
        df["Latitude_raw"] = pd.to_numeric(df["Latitude"], errors="coerce")
        df["Longitude_raw"] = pd.to_numeric(df["Longitude"], errors="coerce")

        # 2. Cleanup and Fallback logic
        latitudes = []
        longitudes = []
        geocode_sources = []

        for _, row in df.iterrows():
            lat = row["Latitude_raw"]
            lng = row["Longitude_raw"]
            station = row["Police Station"]

            # Check if coordinates are valid and within the Karnataka/Bengaluru bounding box
            is_valid = (
                pd.notna(lat) and pd.notna(lng) and
                LAT_MIN <= lat <= LAT_MAX and
                LNG_MIN <= lng <= LNG_MAX
            )

            if is_valid:
                latitudes.append(float(lat))
                longitudes.append(float(lng))
                geocode_sources.append("exact")
            else:
                centroid = get_station_centroid(station)
                latitudes.append(centroid["Latitude"])
                longitudes.append(centroid["Longitude"])
                geocode_sources.append("station_centroid")

        df["Latitude"] = latitudes
        df["Longitude"] = longitudes
        df["geocode_source"] = geocode_sources

        # Clean temporary columns
        df = df.drop(columns=["Latitude_raw", "Longitude_raw"])

        df = _ensure_year_column(df)

        # Persist derived dataset
        try:
            os.makedirs(DERIVED_DATA_DIR, exist_ok=True)
            df.to_csv(DERIVED_CSV_PATH, index=False)
            logger.info("Saved cleaned geo dataset to %s", DERIVED_CSV_PATH)
        except Exception as e:
            logger.warning("Failed to persist cleaned geo CSV: %s", e)

        cls._cached_df = df
        return cls._cached_df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = GeoCleaner.get_cleaned_data()
    print("Cleaned shape:", df.shape)
    print("Geocode sources count:\n", df["geocode_source"].value_counts())

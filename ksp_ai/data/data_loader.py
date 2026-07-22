"""
data_loader.py
--------------
Loads the crime records dataset from PostgreSQL and exposes it as a clean, query-ready
pandas DataFrame plus the controlled vocabularies (police stations, crime
types, years) that the NLU layer needs for entity extraction and spell
correction.

This module has been migrated to use PostgreSQL as the backend data source.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime, date, time
from typing import Optional

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv


def normalize_station(name: str) -> str:
    """Return a canonical form of a police-station name for fuzzy
    matching. Lower-cases, strips punctuation, and collapses whitespace.

    Used by the ``geo_intelligence`` package to compare user-typed station
    names against the keys in ``STATION_CENTROIDS`` regardless of
    capitalization or spacing."""
    if name is None:
        return ""
    cleaned = re.sub(r"[^a-z0-9 ]", "", str(name).lower())
    return re.sub(r"\s+", " ", cleaned).strip()


@dataclass
class Vocabulary:
    """Controlled vocabularies fetched from the database."""
    police_stations: list = field(default_factory=list)
    crime_types: list = field(default_factory=list)
    years: list = field(default_factory=list)


class CrimeDataStore:
    """PostgreSQL-backed view over the crime dataset.

    Responsibilities:
      - Connect to PostgreSQL.
      - Expose controlled vocabularies for entity extraction.
      - Provide a single `query()` method that filters records via SQL.
      - Provide data editing and insertion methods.
    """

    def __init__(self):
        load_dotenv(override=True)
        db_url = os.environ.get("DATABASE_URL")
        if not db_url:
            raise ValueError("DATABASE_URL must be set in .env")
        
        self.engine = create_engine(db_url)
        # Attempt to build vocab immediately to ensure connection works
        try:
            self.vocab: Vocabulary = self._build_vocab()
        except Exception as e:
            print(f"Warning: Could not build vocabulary from DB: {e}")
            self.vocab = Vocabulary()

    def load_all(self) -> pd.DataFrame:
        """Return the full ``crime_records`` table as a DataFrame.

        Used by the ``geo_intelligence`` package to materialize the dataset
        once for coordinate cleanup and centroid computation without
        re-running dozens of SQL queries.
        """
        with self.engine.connect() as conn:
            return pd.read_sql(text("SELECT * FROM crime_records"), conn)

    def _build_vocab(self) -> Vocabulary:
        stations = []
        types = []
        years = []
        
        with self.engine.connect() as conn:
            # Query Police Stations
            res = conn.execute(text("SELECT DISTINCT \"Police Station\" FROM crime_records WHERE \"Police Station\" IS NOT NULL ORDER BY \"Police Station\""))
            stations = [row[0] for row in res]
            
            # Query Types
            res = conn.execute(text("SELECT DISTINCT \"Type\" FROM crime_records WHERE \"Type\" IS NOT NULL ORDER BY \"Type\""))
            types = [row[0] for row in res]
            
            # Query Years
            res = conn.execute(text("SELECT DISTINCT \"Year\" FROM crime_records WHERE \"Year\" IS NOT NULL ORDER BY \"Year\""))
            years = [int(row[0]) for row in res if row[0] is not None]
            
        return Vocabulary(police_stations=stations, crime_types=types, years=years)

    def query(self, filters: dict) -> pd.DataFrame:
        """Filter the dataset via SQL query.
        Returns a Pandas DataFrame compatible with existing layers.
        """
        # ``pd.read_sql`` with a SQLAlchemy engine uses the
        # SQLAlchemy ``:name`` parameter style, not the psycopg2
        # ``%(name)s`` style -- mixing them makes the query raise
        # ``syntax error at or near "%"``. Build named placeholders
        # once and reuse them.
        query_str = "SELECT * FROM crime_records WHERE 1=1"
        params = {}

        if filters.get("police_station"):
            query_str += " AND \"Police Station\" = :police_station"
            params["police_station"] = filters["police_station"]

        if filters.get("crime_type"):
            query_str += " AND \"Type\" = :crime_type"
            params["crime_type"] = filters["crime_type"]

        if filters.get("year"):
            query_str += " AND \"Year\" = :year"
            params["year"] = filters["year"]

        if filters.get("date_from"):
            query_str += " AND \"Date_parsed\" >= :date_from"
            params["date_from"] = filters["date_from"]

        if filters.get("date_to"):
            query_str += " AND \"Date_parsed\" <= :date_to"
            params["date_to"] = filters["date_to"]

        if filters.get("place_contains"):
            query_str += " AND LOWER(\"Place\") LIKE :place_contains"
            params["place_contains"] = f"%{filters['place_contains'].lower()}%"

        if filters.get("case_id"):
            query_str += " AND \"Case_ID\" = :case_id"
            params["case_id"] = filters["case_id"]

        query_str += " ORDER BY \"Date_parsed\" DESC NULLS LAST"

        try:
            df = pd.read_sql(text(query_str), self.engine, params=params)
        except Exception as e:
            print(f"Error executing query: {e}")
            df = pd.DataFrame()

        return df

    def insert_record(self, data: dict) -> str:
        """Insert a new crime record into the database."""
        # Generate a new Case_ID if not provided
        if not data.get("Case_ID"):
            import uuid
            year = data.get("Year", datetime.now().year)
            # Create a simple unique ID for new records
            data["Case_ID"] = f"KSP/SB/{year}/NEW-{str(uuid.uuid4())[:8].upper()}"

        query = text("""
            INSERT INTO crime_records 
            ("Case_ID", "Police Station", "Year", "Type", "Date_parsed", "Time_parsed", "Place", "Latitude", "Longitude")
            VALUES 
            (:Case_ID, :Police_Station, :Year, :Type, :Date_parsed, :Time_parsed, :Place, :Latitude, :Longitude)
        """)
        
        params = {
            "Case_ID": data.get("Case_ID"),
            "Police_Station": data.get("Police Station"),
            "Year": data.get("Year"),
            "Type": data.get("Type"),
            "Date_parsed": data.get("Date_parsed"),
            "Time_parsed": data.get("Time_parsed"),
            "Place": data.get("Place"),
            "Latitude": data.get("Latitude"),
            "Longitude": data.get("Longitude")
        }
        
        with self.engine.connect() as conn:
            with conn.begin():
                conn.execute(query, params)
                
        # Rebuild vocabulary in case new stations/types were added
        self.vocab = self._build_vocab()
        
        return data["Case_ID"]

    def update_record(self, case_id: str, data: dict) -> bool:
        """Update an existing crime record."""
        # Dynamically build the SET clause based on provided data
        set_clauses = []
        params = {"case_id": case_id}
        
        for key in ["Police Station", "Year", "Type", "Date_parsed", "Time_parsed", "Place", "Latitude", "Longitude"]:
            if key in data:
                # Use a safe param name avoiding spaces
                param_name = key.replace(" ", "_")
                set_clauses.append(f'"{key}" = :{param_name}')
                params[param_name] = data[key]
                
        if not set_clauses:
            return False
            
        query_str = f"UPDATE crime_records SET {', '.join(set_clauses)} WHERE \"Case_ID\" = :case_id"
        
        with self.engine.connect() as conn:
            with conn.begin():
                res = conn.execute(text(query_str), params)
                
        self.vocab = self._build_vocab()
        return res.rowcount > 0

if __name__ == "__main__":
    store = CrimeDataStore()
    print("Database connection successful.")
    print("Police stations:", store.vocab.police_stations[:5], "...")
    print("Crime types:", store.vocab.crime_types[:5], "...")
    print("Years:", store.vocab.years)

import os
import sys
import pandas as pd
from sqlalchemy import create_engine
from datetime import datetime, date, time
from dotenv import load_dotenv

# Add parent dir to path to import data_loader functions
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

try:
    from ksp_ai.data.data_loader import _parse_date_cell, _parse_time_cell
except ImportError:
    # If the original file is already overwritten, we can define them here
    def _parse_date_cell(value):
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

    def _parse_time_cell(value):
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


def run_migration():
    # Load .env
    load_dotenv()
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        print("DATABASE_URL is not set in .env")
        return

    excel_path = os.path.join(os.path.dirname(__file__), "..", "ksp_ai", "data", "South Crime Details.xlsx")
    if not os.path.exists(excel_path):
        print(f"Excel file not found at {excel_path}")
        return

    print("Loading Excel file...")
    raw = pd.read_excel(excel_path, sheet_name=0)
    raw = raw[["Police Station", "Year", "Type", "Date", "Time", "Place", "Latitude", "Longitude"]].copy()
    raw = raw.dropna(subset=["Police Station", "Type"])

    print("Cleaning and parsing data...")
    raw["Police Station"] = raw["Police Station"].astype(str).str.strip()
    raw["Type"] = raw["Type"].astype(str).str.strip()
    raw["Date_parsed"] = raw["Date"].apply(_parse_date_cell)
    raw["Time_parsed"] = raw["Time"].apply(_parse_time_cell)
    raw["Year"] = pd.to_numeric(raw["Year"], errors="coerce").astype("Int64")

    raw = raw.reset_index(drop=True)
    raw["Case_ID"] = [
        f"KSP/SB/{int(y) if pd.notna(y) else 'NA'}/{idx:05d}"
        for idx, y in zip(raw.index, raw["Year"])
    ]

    # Drop original Date and Time since we have the parsed ones, and rename parsed ones to be clean
    # Actually, we can keep them as 'Date_parsed' and 'Time_parsed' for compatibility with server.py
    df_to_sql = raw[["Case_ID", "Police Station", "Year", "Type", "Date_parsed", "Time_parsed", "Place", "Latitude", "Longitude"]].copy()

    print("Connecting to PostgreSQL...")
    engine = create_engine(db_url)
    
    print("Writing to 'crime_records' table...")
    # This will create the table and replace if it exists
    df_to_sql.to_sql("crime_records", con=engine, if_exists="replace", index=False)
    
    print(f"Successfully migrated {len(df_to_sql)} records to PostgreSQL.")

if __name__ == "__main__":
    run_migration()

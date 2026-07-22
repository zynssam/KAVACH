# KAVACH

**Knowledge-based AI for Verification And Crime Handling.**
An intelligent Conversational AI designed to act as an advanced interface for the Karnataka State Police (KSP) Crime Database.

## Overview

KAVACH is a full-stack, AI-powered conversational application that allows police officers and analysts to query, filter, and edit crime records using natural language. It understands complex spatial, temporal, and categorical queries without relying on clunky manual forms. 

### Features
* **Natural Language Queries**: Automatically extracts intent, crime types, dates, and locations from user queries (e.g., "Show me all thefts in Koramangala from 2023").
* **PostgreSQL Backend**: Robust, scalable database storage for thousands of case records.
* **Data Editing**: Provides endpoints to insert new case records or update existing ones directly into the database.
* **Modern Frontend Interface**: An interactive UI for conversational chat and data visualization (heatmaps, timelines).
* **Automated Migration**: Scripts included to seamlessly migrate legacy Excel datasets into the modern PostgreSQL format.

---

## Architecture

* **Backend (`server.py` & `ksp_ai/`)**: Built on FastAPI, utilizing a custom NLU pipeline to process messages, match intents, extract entities, and build SQL queries using SQLAlchemy.
* **Frontend (`frontend/`)**: Built with React and TypeScript, providing a clean chat interface, interactive map views, and case timeline visualizations.
* **Database**: PostgreSQL database.

---

## Getting Started

### Prerequisites
1. **Python 3.10+**
2. **Node.js 18+** (for the frontend)
3. **PostgreSQL**: A running instance of PostgreSQL.

### 1. Backend Setup

1. **Clone the repository and enter the directory**:
   ```bash
   cd KAVACH-main
   ```

2. **Set up a Virtual Environment**:
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS/Linux:
   source venv/bin/activate
   ```

3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Environment Variables**:
   * Rename `.env.example` to `.env`.
   * Update the `DATABASE_URL` variable in `.env` to point to your PostgreSQL database.
     ```ini
     DATABASE_URL=postgresql://username:password@localhost:5432/kavach
     ```

### 2. Database Migration

If you have legacy data in `ksp_ai/data/South Crime Details.xlsx`, run the migration script to populate your PostgreSQL database:

```bash
python scripts/migrate_to_postgres.py
```
*This will create the `crime_records` table and insert all cleansed data into your database.*

### 3. Running the Application

**Start the FastAPI Server**:
```bash
python server.py
```
*The backend API will run on `http://127.0.0.1:8000`.*

**Start the Frontend**:
In a new terminal window:
```bash
cd frontend
npm install
npm run dev
```
*The React app will typically be available at `http://localhost:5173` or `http://localhost:3000`.*

---

## API Documentation

Once the backend is running, you can explore the auto-generated Swagger UI documentation at:
**[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)**

Key Endpoints:
* `POST /api/v1/chat/stream`: Main conversational endpoint for interacting with the AI.
* `POST /api/v1/cases`: Add a new crime record.
* `PUT /api/v1/cases/{case_id}`: Edit an existing crime record.

---

## License
MIT License.

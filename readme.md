
# 📊 Stock RAG System — Full Setup Guide

This project builds a **Retrieval-Augmented Generation (RAG)** system for stock market sentiment and price-trend analysis.
It includes:

* A **Dagster ETL pipeline** for collecting stock prices + headlines
* A **PostgreSQL + pgvector** database for similarity search
* A **FastAPI backend** that performs vector search + LLM validation
* A **Streamlit client** for interactive visualizations

Follow the steps below to set up the entire system.


# 📦 1. Install Dependencies for Dagster Pipeline

Navigate to the Dagster pipeline folder:

```bash
cd dagster_pipeline
```

Install Python dependencies:

```bash
pip install -r requirements.txt
```

---

# 🔄 2. Start Database & Services (Docker Compose)

Go to the configuration folder containing `docker-compose.yml`:

```bash
cd ..
docker compose up -d
```

This will start:

* **PostgreSQL**
* **pgvector extension**

Wait a few seconds until containers are healthy.

---

# 🗄️ 3. Run Database Migrations (DDL)

Run the DDL scripts to create required tables:

* `stock_price_history`
* `raw_headlines`
* `rag_context`
* any indexes (including `VECTOR` index)


# 🔁 4. Run the Dagster Pipeline (ETL)

Once tables are created, run Dagster to populate data:

```bash
cd dagster_pipeline
dagster dev
```

Run the assets:

1. `fetch_stock_price_history`
2. `fetch_stock_headlines`
3. `store_stock_rag_context`

Dagster will:

* Download 3 years of stock prices (Yahoo Finance)
* Fetch headlines (MarketAux)
* Generate sentiment, % change, & embeddings
* Store everything in `rag_context`

This step may take several minutes depending on hardware.

---

# 🧠 5. Start the FastAPI Backend (RAG API)

Move to backend directory in the application:

```bash
cd ../backend
pip install -r requirements.txt
```

Start the server:

```bash
uvicorn main:app --reload
```

Backend exposes:

```
POST /analyze
```

It accepts a query and returns:

* cleaned sentiment
* fear/greed score
* relevant symbols
* price trend projections
* validated headlines

---

# 📈 6. Start the Streamlit Client

Now run the interactive UI:

```bash
cd ../client
pip install -r requirements.txt
streamlit run app.py
```

This will open a dashboard where you can:

* submit queries
* view matched stocks
* visualize trends
* compare multiple stocks
* explore sentiment distributions

---

# ✔️ Final System Flow

### **1. Dagster**

Fetches & processes data → stores vectorized stock context into PostgreSQL.

### **2. FastAPI**

Runs vector similarity search → cleans output → returns analysis.

### **3. Streamlit**

Displays interactive graphs & insights.

---

# 🧰 Notes

* Ensure PostgreSQL is running before Dagster.
* Ensure DDL is executed before the pipeline.
* You may integrate Ollama for free LLM validation (optional).
* Use `.env` for DB credentials and API tokens.


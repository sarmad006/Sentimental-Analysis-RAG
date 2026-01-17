from dagster import asset
from pydantic import Json
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
from transformers import pipeline
import psycopg2
from dagster import resource
from psycopg2.extras import Json
import requests

@resource(config_schema={"conn_str": str})
def postgres_resource(init_context):
    conn_str = init_context.resource_config["conn_str"]

    class PostgresConn:
        def get_conn(self):
            return psycopg2.connect(conn_str)

    return PostgresConn()


top_50_companies = [
    "AAPL",  # Apple
    "MSFT",  # Microsoft
    "GOOGL", # Alphabet Class A
    "GOOG",  # Alphabet Class C
    "AMZN",  # Amazon
    "NVDA",  # NVIDIA
    "META",  # Meta Platforms
    "TSLA",  # Tesla
    "BRK.B", # Berkshire Hathaway
    "UNH",   # UnitedHealth Group
    "JNJ",   # Johnson & Johnson
    "V",     # Visa
    "PG",    # Procter & Gamble
    "MA",    # Mastercard
    "HD",    # Home Depot
    "DIS",   # Disney
    "XOM",   # Exxon Mobil
    "CVX",   # Chevron
    "KO",    # Coca-Cola
    "MRK",   # Merck
    "PEP",   # PepsiCo
    "ABBV",  # AbbVie
    "PFE",   # Pfizer
    "NFLX",  # Netflix
    "ADBE",  # Adobe
    "CSCO",  # Cisco
    "ABT",   # Abbott Labs
    "CRM",   # Salesforce
    "ORCL",  # Oracle
    "INTC",  # Intel
    "ACN",   # Accenture
    "AVGO",  # Broadcom
    "MCD",   # McDonald's
    "TMO",   # Thermo Fisher Scientific
    "NKE",   # Nike
    "COST",  # Costco
    "WMT",   # Walmart
    "QCOM",  # Qualcomm
    "TXN",   # Texas Instruments
    "HON",   # Honeywell
    "LLY",   # Eli Lilly
    "LIN",   # Linde
    "PM",    # Philip Morris
    "NEE",   # NextEra Energy
    "AMGN",  # Amgen
    "BMY",   # Bristol-Myers Squibb
    "SBUX",  # Starbucks
    "RTX",   # Raytheon Technologies
    "GS",    # Goldman Sachs
    "BKNG",  # Booking Holdings
    "INTU"   # Intuit
]


@asset(required_resource_keys={"postgres"})
def fetch_stock_price_history(context):
    start_date = (datetime.utcnow() - timedelta(days=3*365)).date()  # last 3 years
    end_date = datetime.utcnow().date()
    pg = context.resources.postgres

    with pg.get_conn() as conn, conn.cursor() as cur:
        for symbol in top_50_companies:
            context.log.info(f"Fetching historical prices for {symbol}")
            df = yf.download(symbol, start=start_date, end=end_date, progress=False)
            df.columns = [col[0] for col in df.columns]
            df = df.reset_index()
            context.log.info(df.columns.tolist())
            for row in df.itertuples():
                cur.execute("""
                    INSERT INTO stock_price_history (symbol, date, open, high, low, close, volume)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol, date) DO NOTHING
                """, (symbol, row.Date, row.Open, row.High, row.Low, row.Close, row.Volume))
        conn.commit()


@asset(required_resource_keys={"postgres"})
def fetch_stock_headlines(context):
    API_TOKEN = "Q85uE731pzStLh77hmYO9iShbMEbqRlxT6geZss9"  
    base_url = "https://api.marketaux.com/v1/news/all"
    limit = 100  # max per request
    page = 1
    all_articles = []

    while True:
        params = {
            "symbols": ",".join(top_50_companies),
            "filter_entities": "true",
            "published_after": "2022-12-01T00:00",
            "published_before": "2025-12-01T23:59",
            "limit": limit,
            "page": page,
            "api_token": "Q85uE731pzStLh77hmYO9iShbMEbqRlxT6geZss9"
        }

        resp = requests.get(base_url, params=params).json()

        articles = resp.get("data", [])
        if not articles:
            break

        all_articles.extend(articles)
        context.log.info(f"Fetched page {page} with {articles} articles")
        page += 1

    # Store into PostgreSQL
    pg = context.resources.postgres
    with pg.get_conn() as conn, conn.cursor() as cur:
        for a in all_articles:
            # Some articles may have multiple entities, store one per symbol
            entities = a.get("entities", [])
            if entities:
                for ent in entities:
                    cur.execute("""
                        INSERT INTO raw_headlines (
                            symbol, headline, published_at, raw_json
                        )
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT DO NOTHING
                    """, (
                        ent.get("symbol"),
                        a.get("title"),
                        a.get("published_at"),
                        Json(a)
                    ))
            else:
                # fallback: store without symbol
                cur.execute("""
                    INSERT INTO raw_headlines (
                        symbol, headline, published_at, raw_json
                    )
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT DO NOTHING
                """, (
                    None,
                    a.get("title"),
                    a.get("published_at"),
                    Json(a)
                ))
        conn.commit()

    context.log.info(f"Inserted {len(all_articles)} stock headlines")
    return all_articles

@asset(required_resource_keys={"postgres"})
def store_stock_rag_context(context):
    pg = context.resources.postgres
    sentiment_model = pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment")

    def pct(a, b):
        return ((a - b) / b * 100) if a and b else None

    with pg.get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, symbol, headline, published_at, raw_json FROM raw_headlines")
        rows = cur.fetchall()
        for row in rows:
            headline_id, symbol, headline, published_at, raw_json = row
            clean_headline = headline.lower().strip()
            sentiment = sentiment_model(clean_headline)[0]

            # Fetch prices
            cur.execute("""
                SELECT close FROM stock_price_history
                WHERE symbol = %s AND date <= %s
                ORDER BY date DESC LIMIT 1
            """, (symbol, published_at))
            price_now = cur.fetchone()
            price_now_val = price_now[0] if price_now else None

            def get_price(days_ago):
                cur.execute("""
                    SELECT close FROM stock_price_history
                    WHERE symbol = %s AND date <= %s
                    ORDER BY date DESC LIMIT 1
                """, (symbol, published_at - timedelta(days=days_ago)))
                row = cur.fetchone()
                return row[0] if row else None

            price_1d = get_price(1)
            price_7d = get_price(7)
            price_30d = get_price(30)

            pct_1d = pct(price_now_val, price_1d)
            pct_7d = pct(price_now_val, price_7d)
            pct_30d = pct(price_now_val, price_30d)

            cur.execute("""
                INSERT INTO rag_context (
                    symbol, headline, clean_headline,
                    sentiment_label, sentiment_score,
                    price_now, price_24h, price_7d, price_30d,
                    pct_change_24h, pct_change_7d, pct_change_30d,
                    published_at, raw_json
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (
                symbol, headline, clean_headline,
                sentiment["label"], sentiment["score"],
                price_now_val, price_1d, price_7d, price_30d,
                pct_1d, pct_7d, pct_30d,
                published_at, Json(raw_json)
            ))
        conn.commit()
    context.log.info("Stored RAG context for all stock headlines.")
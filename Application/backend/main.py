import os
import json
import re
import logging
from typing import List

import numpy as np
import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv

import torch
from sentence_transformers import SentenceTransformer
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

# --------------------------------------------------
# ENV & LOGGING
# --------------------------------------------------
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

# --------------------------------------------------
# FASTAPI
# --------------------------------------------------
app = FastAPI(title="Crypto RAG with HF Validation")

# --------------------------------------------------
# DATABASE
# --------------------------------------------------
conn = psycopg2.connect(
    host=os.getenv("DB_HOST"),
    dbname=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD")
)

# --------------------------------------------------
# EMBEDDING MODEL
# --------------------------------------------------
embedder = SentenceTransformer("all-MiniLM-L6-v2")

# --------------------------------------------------
# LLM VALIDATION MODEL (HUGGING FACE)
# --------------------------------------------------
LLM_NAME = "google/flan-t5-base"  # upgrade from small
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

tokenizer = AutoTokenizer.from_pretrained(LLM_NAME)
llm = AutoModelForSeq2SeqLM.from_pretrained(LLM_NAME).to(DEVICE)
llm.eval()

# --------------------------------------------------
# SCHEMAS
# --------------------------------------------------
class QueryRequest(BaseModel):
    query: str


class ValidationResult(BaseModel):
    relevance_score: float
    issues: List[str]
    should_retrieve_again: bool


# --------------------------------------------------
# JSON EXTRACTION (DEFENSIVE)
# --------------------------------------------------
def extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("No valid JSON found")
    return json.loads(match.group())


# --------------------------------------------------
# LLM VALIDATION (LOCAL, DETERMINISTIC)
# --------------------------------------------------
def llm_validate(raw_output: dict, query: str) -> ValidationResult:
    prompt = f"""
You are a strict JSON validation model.

Rules:
- Output ONLY valid JSON
- No markdown
- No explanation
- No trailing commas

User query:
{query}

Backend output:
{json.dumps(raw_output)}

Return exactly this schema:
{{
  "relevance_score": float,
  "issues": string[],
  "should_retrieve_again": boolean
}}
"""

    try:
        inputs = tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=1024
        ).to(DEVICE)

        with torch.inference_mode():
            outputs = llm.generate(
                **inputs,
                max_new_tokens=150,
                do_sample=False,
                temperature=0.0
            )

        text = tokenizer.decode(outputs[0], skip_special_tokens=True)
        parsed = extract_json(text)

        return ValidationResult(**parsed)

    except Exception as e:
        logging.error(f"Validation failed: {e}")
        return ValidationResult(
            relevance_score=1.0,
            issues=[],
            should_retrieve_again=False
        )


# --------------------------------------------------
# API ENDPOINT
# --------------------------------------------------
@app.post("/analyze")
def analyze(req: QueryRequest):
    logging.info(f"Query received: {req.query}")

    # -----------------------------
    # 1. VECTOR SEARCH
    # -----------------------------
    qvec = embedder.encode(req.query).tolist()
    vec_str = "[" + ",".join(map(str, qvec)) + "]"

    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT
                symbol,
                clean_headline,
                sentiment_score::float,
                pct_change_24h::float,
                pct_change_7d::float,
                pct_change_30d::float
            FROM rag_context
            ORDER BY embedding <-> %s::vector
            LIMIT 20;
            """,
            (vec_str,)
        )
        rows = cur.fetchall()
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    # -----------------------------
    # 2. CLEAN DATA
    # -----------------------------
    cleaned = []
    for r in rows:
        if r["sentiment_score"] is None:
            continue
        if abs(r["pct_change_7d"] or 0) > 60:
            continue
        if not r["clean_headline"]:
            continue
        cleaned.append(r)

    if not cleaned:
        cleaned = rows

    # -----------------------------
    # 3. AGGREGATION
    # -----------------------------
    sentiments = [r["sentiment_score"] for r in cleaned]
    sentiment_avg = float(np.mean(sentiments)) if sentiments else 0.0
    fear_greed = int((sentiment_avg + 1) * 50)

    symbols = list({r["symbol"] for r in cleaned})

    # -----------------------------
    # 4. FUTURE SIMULATION
    # -----------------------------
    sf = 1 + sentiment_avg
    for r in cleaned:
        r["future_24h"] = (r["pct_change_24h"] or 0) * sf
        r["future_7d"] = (r["pct_change_7d"] or 0) * sf
        r["future_30d"] = (r["pct_change_30d"] or 0) * sf

    # -----------------------------
    # 5. RAW OUTPUT
    # -----------------------------
    raw_output = {
        "sentiment": sentiment_avg,
        "fear_greed": fear_greed,
        "symbols": symbols,
        "price_trends": cleaned,
        "headlines": [r["clean_headline"] for r in cleaned],
    }

    # -----------------------------
    # 6. VALIDATION LAYER
    # -----------------------------
    validation = llm_validate(raw_output, req.query)
    logging.info(f"Validation: {validation.dict()}")

    print("returning response", raw_output, validation.dict())
    return {
        "data": raw_output,
        "validation": validation
    }

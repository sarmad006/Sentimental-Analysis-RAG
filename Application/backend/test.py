from sentence_transformers import SentenceTransformer
import psycopg2

model = SentenceTransformer("all-MiniLM-L6-v2")

conn = psycopg2.connect(
    host="localhost",
    dbname="crypto_db",
    user="postgres",
    password="password"
)
cursor = conn.cursor()

cursor.execute("SELECT id, clean_headline FROM rag_context WHERE embedding IS NULL;")
rows = cursor.fetchall()

for row in rows:
    row_id, text = row
    emb = model.encode(text).tolist()

    cursor.execute("""
        UPDATE rag_context
        SET embedding = %s
        WHERE id = %s;
    """, (emb, row_id))

conn.commit()
cursor.close()
conn.close()

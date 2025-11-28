from fastapi import FastAPI, UploadFile, File, Form
from pathlib import Path
import uuid
from .ingest import process_file
from .llama_client import LlamaClient
from .neo4j_client import run_cypher
from .config import settings

app = FastAPI(title="Graph-RAG Seed API")

# Initialize LLaMA client safely
llama = None
try:
    llama = LlamaClient()
except Exception as e:
    print(f"LLaMA initialization failed: {e}")
    llama = None

# Ensure upload directory exists
UPLOAD_DIR = Path('/tmp/uploads')
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@app.post('/ingest')
async def ingest(file: UploadFile = File(...)):
    # Save uploaded file
    filename = UPLOAD_DIR / f"{uuid.uuid4().hex}_{file.filename}"
    with open(filename, 'wb') as f:
        f.write(await file.read())

    # Process file using ingestion pipeline
    res = process_file(str(filename))
    return {"status": "ok", "detail": res}


@app.post('/query')
async def query(question: str = Form(...)):
    if llama is None:
        return {"error": "LLaMA client not available on server"}

    # Generate Cypher query using LLaMA
    cypher = llama.generate_cypher(question)
    # Execute query on Neo4j
    data = run_cypher(cypher)
    # Generate final answer
    answer = llama.generate_answer(question, data)
    return {"cypher": cypher, "data": data, "answer": answer}

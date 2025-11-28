"""
Configuration for Graph RAG Chat System
"""
import os
from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).parent
DATA_SOURCE = Path("/Users/arabiahossain/Documents/bit/graph/output copy 3")
OUTPUT_DIR = BASE_DIR / "output"

# Create output directory if it doesn't exist
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Output file paths
CHUNKS_FILE = OUTPUT_DIR / "chunks.json"
KNOWLEDGE_GRAPH_FILE = OUTPUT_DIR / "knowledge_graph.json"

# Neo4j Configuration
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password1142")  # Your password
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")

# Entity Extraction Configuration
USE_SIMPLE_EXTRACTOR = False  # Set to False to use Relik for extraction

# LLM Configuration (Ollama)
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.2")  # Default Ollama model
OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434/api/generate")

# Chunking Configuration
CHUNK_SIZE = 1000  # characters per chunk
CHUNK_OVERLAP = 200  # overlap between chunks
SAMPLE_SIZE = 10  # number of documents for sample mode (set high for full processing)

# Project type patterns for entity extraction
PROJECT_TYPES = ["HVDC", "SynCon", "OWF", "CCPP", "STATCOM", "VSC"]

print(f"Configuration loaded:")
print(f"  Data source: {DATA_SOURCE}")
print(f"  Output dir: {OUTPUT_DIR}")
print(f"  Neo4j: {NEO4J_URI}")

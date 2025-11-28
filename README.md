# Graph RAG Pipeline

A Graph-based Retrieval Augmented Generation (RAG) system that extracts entities and relationships from documents, stores them in Neo4j, and enables natural language querying.

## Features

- **Document Chunking**: Processes markdown files into manageable chunks
- **Entity Extraction**: Uses Relik (ML-based NER and Relation Extraction) to extract entities and relationships
- **Knowledge Graph Storage**: Stores extracted data in Neo4j graph database
- **Natural Language Querying**: Query the knowledge graph using natural language questions
- **Incremental Processing**: Only processes new files, skips already processed documents

## Requirements

- Python 3.11+ (required for Relik)
- Neo4j Database (running locally or remote)
- Ollama (optional, for LLM-based answer generation)

## Installation

1. **Clone the repository**
```bash
git clone https://github.com/Arabiabits/graph-rag-pipeline.git
cd graph-rag-pipeline
```

2. **Create a Python 3.11 virtual environment**
```bash
python3.11 -m venv venv311
source venv311/bin/activate  # On Windows: venv311\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Configure Neo4j**

Edit `src/app/config.py` to set your Neo4j credentials:
```python
NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "your_password"
```

5. **Set your data source**

Edit `src/app/config.py` to point to your markdown files:
```python
DATA_SOURCE = Path("/path/to/your/markdown/files")
```

## Usage

### Run Full Pipeline
```bash
cd src/app
python pipeline.py --mode full --sample  # Process sample files
python pipeline.py --mode full           # Process all files
```

### Individual Steps
```bash
python pipeline.py --mode chunk --sample   # Only chunking
python pipeline.py --mode extract          # Only extraction
python pipeline.py --mode load             # Only Neo4j loading
python pipeline.py --mode query            # Interactive query mode
```

### Query Mode
```bash
python pipeline.py --mode query
```

Example questions:
- "How many projects are there?"
- "List all entity types"
- "How many entities are in the graph?"

## Project Structure

```
graph-rag-pipeline/
├── src/app/
│   ├── config.py              # Configuration settings
│   ├── pipeline.py            # Main pipeline script
│   └── services/
│       ├── markdown_chunker.py    # Document chunking
│       ├── relik_extractor.py     # Entity/relation extraction
│       ├── neo4j_loader.py        # Neo4j data loading
│       ├── llm_query_generator.py # Cypher query generation
│       └── query_executor.py      # Query execution
├── requirements.txt
└── README.md
```

## Configuration

Key settings in `src/app/config.py`:

| Setting | Description | Default |
|---------|-------------|---------|
| `DATA_SOURCE` | Path to markdown files | Required |
| `CHUNK_SIZE` | Characters per chunk | 1000 |
| `CHUNK_OVERLAP` | Overlap between chunks | 200 |
| `SAMPLE_SIZE` | Files to process in sample mode | 1 |
| `NEO4J_URI` | Neo4j connection URI | bolt://localhost:7687 |

## License

MIT License

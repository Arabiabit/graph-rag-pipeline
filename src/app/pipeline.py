#!/usr/bin/env python3
"""
Main Pipeline Script: End-to-End Graph RAG System
Chunk -> Extract -> Neo4j -> Query -> Answer

Usage:
    python pipeline.py --mode full --sample    # Full pipeline with sample data
    python pipeline.py --mode chunk --sample   # Only chunking
    python pipeline.py --mode extract          # Only extraction
    python pipeline.py --mode load             # Only load to Neo4j
    
                            # Interactive query mode
"""
import sys
import argparse
from pathlib import Path

# Add current directory to path
sys.path.insert(0, str(Path(__file__).parent))

from config import *
from services.markdown_chunker import MarkdownChunker
from services.neo4j_loader import Neo4jLoader
from services.llm_query_generator import LLMQueryGenerator
from services.query_executor import QueryExecutor

# Try to use Relik extractor, fall back to simple if not available
try:
    from services.relik_extractor import RelikExtractor, RELIK_AVAILABLE
    if RELIK_AVAILABLE:
        Extractor = RelikExtractor
        print("   ✅ Using Relik for entity extraction")
    else:
        from services.simple_extractor import SimpleExtractor as Extractor
        print("   ⚠️ Relik not available, using simple extractor")
except ImportError:
    from services.simple_extractor import SimpleExtractor as Extractor
    print("   ⚠️ Using simple extractor")


def run_chunking(sample_mode: bool = False):
    """Step 1: Chunk markdown files"""
    print("\n" + "=" * 60)
    print("STEP 1: MARKDOWN CHUNKING")
    print("=" * 60)

    chunker = MarkdownChunker()
    chunks = chunker.process_all(sample_mode=sample_mode)

    if chunks:
        chunker.save_chunks(chunks)

    return chunks


def run_extraction(chunks: list):
    """Step 2: Extract entities and relations"""
    print("\n" + "=" * 60)
    print("STEP 2: ENTITY & RELATION EXTRACTION")
    print("=" * 60)

    extractor = Extractor()
    results = extractor.process_chunks(chunks)
    kg = extractor.build_knowledge_graph(results)
    extractor.save_knowledge_graph(kg)

    return kg


def run_loading(kg: dict, chunks: list = None):
    """Step 3: Load to Neo4j"""
    print("\n" + "=" * 60)
    print("STEP 3: LOAD TO NEO4J")
    print("=" * 60)

    loader = Neo4jLoader()
    loader.load_knowledge_graph(kg, chunks)
    loader.close()


def run_query_mode():
    """Step 4: Interactive query mode"""
    print("\n" + "=" * 60)
    print("INTERACTIVE QUERY MODE")
    print("=" * 60)

    generator = LLMQueryGenerator()
    executor = QueryExecutor()

    print("""
🔍 Ask questions about the knowledge graph!
   Examples:
   - How many HVDC projects are there?
   - How many SynCon projects?
   - List all project types
   - How many entities are in the graph?

   Type 'exit' or 'quit' to exit.
""")

    while True:
        try:
            question = input("\n❓ Your question: ").strip()

            if question.lower() in ['exit', 'quit', 'q']:
                print("\n👋 Goodbye!")
                break

            if not question:
                continue

            # Generate Cypher query
            cypher = generator.generate_cypher(question)
            print(f"\n📝 Cypher Query:\n{cypher}")

            # Execute and get answer
            result = executor.query_and_answer(question, cypher)

            print(f"\n✅ Answer: {result['answer']}")

            # Show raw data if needed
            if result['data'] and len(result['data']) <= 5:
                print(f"\n📊 Raw data: {result['data']}")

        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}")

    executor.close()


def run_single_query(question: str):
    """Run a single query without interactive mode"""
    print("\n" + "=" * 60)
    print("SINGLE QUERY MODE")
    print("=" * 60)

    generator = LLMQueryGenerator()
    executor = QueryExecutor()

    print(f"\n❓ Question: {question}")

    # Generate Cypher query
    cypher = generator.generate_cypher(question)
    print(f"\n📝 Cypher Query:\n{cypher}")

    # Execute and get answer
    result = executor.query_and_answer(question, cypher)

    print(f"\n✅ Answer: {result['answer']}")

    if result['data']:
        print(f"\n📊 Raw data: {result['data']}")

    executor.close()

    return result


def main():
    parser = argparse.ArgumentParser(description="Graph RAG Pipeline")
    parser.add_argument("--mode", type=str, default="full",
                        choices=["full", "chunk", "extract", "load", "query"],
                        help="Pipeline mode: full, chunk, extract, load, or query")
    parser.add_argument("--sample", action="store_true",
                        help="Use sample mode (process fewer files)")
    parser.add_argument("--skip-chunk", action="store_true",
                        help="Skip chunking step (use existing chunks.json)")
    parser.add_argument("--skip-extract", action="store_true",
                        help="Skip extraction step (use existing knowledge_graph.json)")
    parser.add_argument("--question", type=str, default=None,
                        help="Single question to query (non-interactive)")

    args = parser.parse_args()

    print("\n" + "=" * 60)
    print("GRAPH RAG PIPELINE")
    print("=" * 60)
    print(f"Mode: {args.mode}")
    print(f"Sample: {args.sample}")

    try:
        if args.mode == "chunk":
            run_chunking(sample_mode=args.sample)

        elif args.mode == "extract":
            chunker = MarkdownChunker()
            chunks = chunker.load_chunks()
            if chunks:
                run_extraction(chunks)
            else:
                print("❌ No chunks found. Run with --mode chunk first.")

        elif args.mode == "load":
            extractor = Extractor()
            kg = extractor.load_knowledge_graph()
            if kg:
                chunker = MarkdownChunker()
                chunks = chunker.load_chunks()
                run_loading(kg, chunks)
            else:
                print("❌ No knowledge graph found. Run with --mode extract first.")

        elif args.mode == "query":
            if args.question:
                run_single_query(args.question)
            else:
                run_query_mode()

        elif args.mode == "full":
            # Step 1: Chunking (incremental - only new files)
            if args.skip_chunk:
                print("\n⏭️ Skipping chunking (using existing chunks)")
                chunker = MarkdownChunker()
                chunks = chunker.load_chunks()
            else:
                chunks = run_chunking(sample_mode=args.sample)

            # If no new chunks, check if we have existing data
            if not chunks:
                chunker = MarkdownChunker()
                existing_chunks = chunker.load_chunks()
                if existing_chunks:
                    print("\n✅ No new files to process. Database is already up to date!")
                    print("=" * 60)
                    print("Run 'python pipeline.py --mode query' to start querying!")
                    return
                else:
                    print("❌ No chunks available. Exiting.")
                    return

            # Step 2: Extraction (only for new chunks)
            if args.skip_extract:
                print("\n⏭️ Skipping extraction (using existing knowledge graph)")
                extractor = Extractor()
                kg = extractor.load_knowledge_graph()
            else:
                kg = run_extraction(chunks)

            if not kg:
                print("❌ No knowledge graph available. Exiting.")
                return

            # Step 3: Load to Neo4j (incremental - only adds new data)
            run_loading(kg, chunks)

            # Step 4: Query mode
            print("\n" + "=" * 60)
            print("✅ PIPELINE COMPLETE!")
            print("=" * 60)
            print("\nRun 'python pipeline.py --mode query' to start querying!")

    except Exception as e:
        print(f"\n❌ Pipeline error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

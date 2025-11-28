"""
Simple Entity Extractor (Fallback - no Relik required)
Uses basic pattern matching to extract entities and relations
"""
import json
import re
import hashlib
from pathlib import Path
from typing import List, Dict, Tuple
from tqdm import tqdm

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import KNOWLEDGE_GRAPH_FILE, PROJECT_TYPES


class SimpleExtractor:
    """
    Simple entity and relation extractor using pattern matching.
    This is a fallback when Relik is not available.
    """

    def __init__(self):
        # Patterns for entity extraction
        self.project_patterns = PROJECT_TYPES
        self.technical_patterns = [
            r'\b(\d+(?:\.\d+)?)\s*(kV|MW|MVA|Hz|A|V|GW)\b',  # Technical values
            r'\b(voltage|power|current|frequency|transformer|converter|inverter)\b',
            r'\b(substation|grid|cable|transmission|distribution)\b',
        ]

    def extract_entities(self, text: str, chunk_id: str) -> List[Dict]:
        """Extract entities from text using pattern matching"""
        entities = []
        seen = set()

        # Extract project types
        for pt in self.project_patterns:
            if pt.lower() in text.lower():
                entity_id = f"{pt}_{hashlib.md5(pt.encode()).hexdigest()[:8]}"
                if entity_id not in seen:
                    entities.append({
                        "id": entity_id,
                        "type": "ProjectType",
                        "text": pt,
                        "source_chunk": chunk_id
                    })
                    seen.add(entity_id)

        # Extract technical values
        for pattern in self.technical_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches[:5]:  # Limit to 5 per pattern
                if isinstance(match, tuple):
                    value = " ".join(match)
                else:
                    value = match

                entity_id = f"tech_{hashlib.md5(value.encode()).hexdigest()[:8]}"
                if entity_id not in seen and len(value) > 2:
                    entities.append({
                        "id": entity_id,
                        "type": "TechnicalValue",
                        "text": value,
                        "source_chunk": chunk_id
                    })
                    seen.add(entity_id)

        return entities

    def extract_relations(self, chunk: Dict, entities: List[Dict]) -> List[Dict]:
        """Extract relations between entities and chunk"""
        relations = []

        chunk_id = chunk.get("chunk_id", "unknown")
        project_id = chunk.get("project_id", "Unknown")
        project_type = chunk.get("project_type", "Unknown")

        for entity in entities:
            # Create MENTIONS relation: Chunk mentions Entity
            relations.append({
                "type": "MENTIONS",
                "source": chunk_id,
                "target": entity["id"],
                "source_type": "Chunk",
                "target_type": entity["type"]
            })

            # Create BELONGS_TO relation: Entity belongs to Project
            if project_id != "Unknown":
                relations.append({
                    "type": "BELONGS_TO",
                    "source": entity["id"],
                    "target": project_id,
                    "source_type": entity["type"],
                    "target_type": "Project"
                })

        return relations

    def process_chunk(self, chunk: Dict) -> Dict:
        """Process a single chunk and extract entities and relations"""
        text = chunk.get("text", "")
        chunk_id = chunk.get("chunk_id", "unknown")

        entities = self.extract_entities(text, chunk_id)
        relations = self.extract_relations(chunk, entities)

        return {
            "chunk_id": chunk_id,
            "entities": entities,
            "relations": relations
        }

    def process_chunks(self, chunks: List[Dict]) -> List[Dict]:
        """Process all chunks and extract entities/relations"""
        print(f"\n🔍 Extracting entities from {len(chunks)} chunks...")

        results = []
        for chunk in tqdm(chunks, desc="Extracting entities"):
            result = self.process_chunk(chunk)
            results.append(result)

        # Statistics
        total_entities = sum(len(r["entities"]) for r in results)
        total_relations = sum(len(r["relations"]) for r in results)

        print(f"\n✅ Extraction complete:")
        print(f"   Total entities: {total_entities}")
        print(f"   Total relations: {total_relations}")

        return results

    def build_knowledge_graph(self, results: List[Dict]) -> Dict:
        """Build a knowledge graph from extraction results"""
        kg = {
            "entities": {},
            "relations": [],
            "projects": {},
            "chunks": []
        }

        for result in results:
            chunk_id = result["chunk_id"]
            kg["chunks"].append(chunk_id)

            # Add entities (deduplicate)
            for entity in result["entities"]:
                entity_id = entity["id"]
                if entity_id not in kg["entities"]:
                    kg["entities"][entity_id] = entity

            # Add relations
            kg["relations"].extend(result["relations"])

        # Extract unique projects from chunk IDs
        for chunk_id in kg["chunks"]:
            # Parse project ID from chunk_id
            parts = chunk_id.split("_")
            if len(parts) >= 4:
                project_id = "_".join(parts[:4])  # e.g., GC21_006_SynCon_Litgrid
                if project_id not in kg["projects"]:
                    # Determine project type
                    project_type = "Unknown"
                    for pt in PROJECT_TYPES:
                        if pt.lower() in project_id.lower():
                            project_type = pt
                            break

                    kg["projects"][project_id] = {
                        "id": project_id,
                        "type": project_type
                    }

        print(f"\n📊 Knowledge Graph Statistics:")
        print(f"   Unique entities: {len(kg['entities'])}")
        print(f"   Total relations: {len(kg['relations'])}")
        print(f"   Projects: {len(kg['projects'])}")
        print(f"   Chunks: {len(kg['chunks'])}")

        return kg

    def save_knowledge_graph(self, kg: Dict, output_path: Path = None):
        """Save knowledge graph to JSON file"""
        output_path = output_path or KNOWLEDGE_GRAPH_FILE
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(kg, f, indent=2, ensure_ascii=False)

        print(f"\n💾 Saved knowledge graph to: {output_path}")

    def load_knowledge_graph(self, input_path: Path = None) -> Dict:
        """Load knowledge graph from JSON file"""
        input_path = input_path or KNOWLEDGE_GRAPH_FILE

        if not input_path.exists():
            print(f"❌ Knowledge graph file not found: {input_path}")
            return {}

        with open(input_path, 'r', encoding='utf-8') as f:
            kg = json.load(f)

        print(f"📂 Loaded knowledge graph from: {input_path}")
        return kg


# CLI for standalone testing
if __name__ == "__main__":
    import argparse
    from markdown_chunker import MarkdownChunker

    parser = argparse.ArgumentParser(description="Simple Entity Extractor")
    parser.add_argument("--sample", action="store_true", help="Use sample mode")
    args = parser.parse_args()

    # Load chunks
    chunker = MarkdownChunker()
    chunks = chunker.load_chunks()

    if not chunks:
        print("No chunks found. Run markdown_chunker.py first.")
        exit(1)

    # Extract entities
    extractor = SimpleExtractor()
    results = extractor.process_chunks(chunks)

    # Build and save knowledge graph
    kg = extractor.build_knowledge_graph(results)
    extractor.save_knowledge_graph(kg)

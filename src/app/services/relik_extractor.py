"""
Relik-based Entity and Relation Extractor
Uses Relik for advanced NER and relation extraction
"""
import json
import hashlib
from pathlib import Path
from typing import List, Dict, Tuple
from tqdm import tqdm

try:
    from relik import Relik
    from relik.inference.data.objects import RelikOutput
    RELIK_AVAILABLE = True
except ImportError:
    RELIK_AVAILABLE = False
    print("⚠️ Relik not available. Install with: pip install relik")

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import KNOWLEDGE_GRAPH_FILE, PROJECT_TYPES


class RelikExtractor:
    """
    Entity and relation extractor using Relik.
    Falls back to simple extraction if Relik is not available.
    """

    def __init__(self, model_name: str = "relik-ie/relik-relation-extraction-small"):
        """
        Initialize Relik extractor.

        Args:
            model_name: Relik model to use for extraction
        """
        self.relik = None
        self.model_name = model_name

        if not RELIK_AVAILABLE:
            raise RuntimeError("❌ Relik is required but not installed. Install with: pip install relik")

        print(f"\n🔧 Loading Relik model: {model_name}")
        self.relik = Relik.from_pretrained(model_name)
        print("   ✅ Relik loaded successfully!")

    def extract_with_relik(self, text: str, chunk_id: str) -> Tuple[List[Dict], List[Dict]]:
        """Extract entities and relations using Relik"""
        entities = []
        relations = []
        seen_entities = set()

        try:
            # Run Relik extraction
            output: RelikOutput = self.relik(text)

            # Extract entities from spans
            if hasattr(output, 'spans') and output.spans:
                for span in output.spans:
                    entity_text = span.text if hasattr(span, 'text') else str(span)
                    entity_type = span.label if hasattr(span, 'label') else "Entity"

                    entity_id = f"relik_{hashlib.md5(entity_text.encode()).hexdigest()[:8]}"

                    if entity_id not in seen_entities:
                        entities.append({
                            "id": entity_id,
                            "type": entity_type,
                            "text": entity_text,
                            "source_chunk": chunk_id
                        })
                        seen_entities.add(entity_id)

            # Extract relations from triplets
            if hasattr(output, 'triplets') and output.triplets:
                for triplet in output.triplets:
                    subject = triplet.subject if hasattr(triplet, 'subject') else None
                    predicate = triplet.predicate if hasattr(triplet, 'predicate') else None
                    obj = triplet.object if hasattr(triplet, 'object') else None

                    if subject and predicate and obj:
                        subject_text = subject.text if hasattr(subject, 'text') else str(subject)
                        obj_text = obj.text if hasattr(obj, 'text') else str(obj)
                        rel_type = predicate.text if hasattr(predicate, 'text') else str(predicate)

                        subject_id = f"relik_{hashlib.md5(subject_text.encode()).hexdigest()[:8]}"
                        obj_id = f"relik_{hashlib.md5(obj_text.encode()).hexdigest()[:8]}"

                        relations.append({
                            "type": rel_type.upper().replace(" ", "_"),
                            "source": subject_id,
                            "target": obj_id,
                            "source_type": "Entity",
                            "target_type": "Entity"
                        })

        except Exception as e:
            print(f"   ⚠️ Relik extraction error: {e}")

        return entities, relations

    def extract_simple(self, text: str, chunk_id: str) -> Tuple[List[Dict], List[Dict]]:
        """Simple pattern-based extraction (fallback)"""
        import re

        entities = []
        relations = []
        seen = set()

        # Extract project types
        for pt in PROJECT_TYPES:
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
        tech_patterns = [
            r'\b(\d+(?:\.\d+)?)\s*(kV|MW|MVA|Hz|A|V|GW)\b',
            r'\b(voltage|power|current|frequency|transformer|converter|inverter)\b',
        ]

        for pattern in tech_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches[:5]:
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

        return entities, relations

    def extract(self, text: str, chunk_id: str) -> Tuple[List[Dict], List[Dict]]:
        """Extract entities and relations from text using Relik only"""
        if self.relik is None:
            raise RuntimeError("❌ Relik model not loaded. Cannot extract without Relik.")
        return self.extract_with_relik(text, chunk_id)

    def process_chunk(self, chunk: Dict) -> Dict:
        """Process a single chunk and extract entities and relations"""
        text = chunk.get("text", "")
        chunk_id = chunk.get("chunk_id", "unknown")
        project_id = chunk.get("project_id", "Unknown")

        entities, relations = self.extract(text, chunk_id)

        # Add chunk-to-entity relations
        for entity in entities:
            relations.append({
                "type": "MENTIONS",
                "source": chunk_id,
                "target": entity["id"],
                "source_type": "Chunk",
                "target_type": entity["type"]
            })

            # Add entity-to-project relation
            if project_id != "Unknown":
                relations.append({
                    "type": "BELONGS_TO",
                    "source": entity["id"],
                    "target": project_id,
                    "source_type": entity["type"],
                    "target_type": "Project"
                })

        return {
            "chunk_id": chunk_id,
            "entities": entities,
            "relations": relations
        }

    def process_chunks(self, chunks: List[Dict]) -> List[Dict]:
        """Process all chunks and extract entities/relations"""
        extractor_type = "Relik" if self.relik else "Simple"
        print(f"\n🔍 Extracting entities using {extractor_type} from {len(chunks)} chunks...")

        results = []
        for chunk in tqdm(chunks, desc=f"Extracting ({extractor_type})"):
            result = self.process_chunk(chunk)
            results.append(result)

        # Statistics
        total_entities = sum(len(r["entities"]) for r in results)
        total_relations = sum(len(r["relations"]) for r in results)

        print(f"\n✅ Extraction complete ({extractor_type}):")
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
            parts = chunk_id.split("_")
            if len(parts) >= 4:
                project_id = "_".join(parts[:4])
                if project_id not in kg["projects"]:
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
    print("Testing Relik Extractor...")

    extractor = RelikExtractor()

    # Test text
    test_text = """
    The SynCon project involves a 400 MW synchronous condenser installation.
    The HVDC converter station operates at 500 kV with a transmission capacity of 1000 MW.
    """

    entities, relations = extractor.extract(test_text, "test_chunk_1")

    print(f"\nEntities found: {len(entities)}")
    for e in entities:
        print(f"  - {e['type']}: {e['text']}")

    print(f"\nRelations found: {len(relations)}")
    for r in relations:
        print(f"  - {r['source']} --[{r['type']}]--> {r['target']}")

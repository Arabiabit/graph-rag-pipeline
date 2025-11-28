"""
LLM-based Cypher Query Generator
Uses Ollama (or fallback templates) to convert natural language to Cypher queries
"""
import json
import requests
from typing import Dict, Optional
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import LLM_MODEL, OLLAMA_API_URL, PROJECT_TYPES


class LLMQueryGenerator:
    def __init__(self, model: str = None, api_url: str = None):
        self.model = model or LLM_MODEL
        self.api_url = api_url or OLLAMA_API_URL
        self.ollama_available = self._check_ollama()

        if self.ollama_available:
            print(f"   ✅ Ollama available with model: {self.model}")
        else:
            print("   ⚠️ Ollama not available, using template-based queries")

    def _check_ollama(self) -> bool:
        """Check if Ollama is running and model is available"""
        try:
            # Check if Ollama is running
            response = requests.get("http://localhost:11434/api/tags", timeout=5)
            if response.status_code != 200:
                return False

            # Check if model is available
            models = response.json().get("models", [])
            model_names = [m.get("name", "").split(":")[0] for m in models]

            if self.model.split(":")[0] in model_names:
                return True
            else:
                print(f"   ⚠️ Model '{self.model}' not found. Available: {model_names[:5]}")
                # Try to use first available model
                if models:
                    self.model = models[0].get("name", "llama3.2")
                    print(f"   → Using: {self.model}")
                    return True
            return False

        except Exception as e:
            return False

    def get_schema(self) -> str:
        """Get the graph schema for the LLM prompt"""
        schema = """
Neo4j Graph Schema:
- Node Labels: Project, Chunk, Entity
- Project properties: id (string), type (string: HVDC, SynCon, OWF, CCPP, etc.)
- Chunk properties: id (string), project_id (string), project_type (string), source_file (string)
- Entity properties: id (string), type (string), text (string), source_chunk (string)
- Relationships:
  - (Chunk)-[:BELONGS_TO]->(Project)
  - (Chunk)-[:MENTIONS]->(Entity)
  - (Entity)-[:BELONGS_TO]->(Project)
"""
        return schema

    def generate_cypher_with_ollama(self, user_query: str) -> Optional[str]:
        """Generate Cypher query using Ollama LLM"""
        if not self.ollama_available:
            return None

        schema = self.get_schema()

        prompt = f"""You are an expert in Neo4j Cypher query generation.

{schema}

Convert the following user question into a valid Cypher query.
Return ONLY the Cypher query, nothing else. No explanations.

User Question: {user_query}

Cypher Query:"""

        try:
            response = requests.post(
                self.api_url,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.1,
                        "num_predict": 256
                    }
                },
                timeout=60
            )

            if response.status_code == 200:
                result = response.json()
                cypher = result.get("response", "").strip()

                # Clean up the response
                cypher = cypher.replace("```cypher", "").replace("```", "").strip()

                # Basic validation
                if cypher and ("MATCH" in cypher.upper() or "RETURN" in cypher.upper()):
                    return cypher

        except Exception as e:
            print(f"   ⚠️ Ollama error: {e}")

        return None

    def generate_cypher_template(self, user_query: str) -> str:
        """Generate Cypher query using templates (fallback)"""
        query_lower = user_query.lower()

        # Count projects by type
        for pt in PROJECT_TYPES:
            if pt.lower() in query_lower and ("how many" in query_lower or "count" in query_lower):
                return f"""
MATCH (p:Project {{type: '{pt}'}})
RETURN count(p) as count, '{pt}' as project_type
"""

        # List all projects
        if "list" in query_lower and "project" in query_lower:
            return """
MATCH (p:Project)
RETURN p.id as project_id, p.type as project_type
ORDER BY p.type, p.id
"""

        # Count all projects
        if "how many" in query_lower and "project" in query_lower:
            return """
MATCH (p:Project)
RETURN count(p) as total_projects
"""

        # Count by type
        if "type" in query_lower or "category" in query_lower:
            return """
MATCH (p:Project)
RETURN p.type as project_type, count(p) as count
ORDER BY count DESC
"""

        # Count entities
        if "entit" in query_lower:
            return """
MATCH (e:Entity)
RETURN e.type as entity_type, count(e) as count
ORDER BY count DESC
"""

        # Count chunks
        if "chunk" in query_lower:
            return """
MATCH (c:Chunk)
RETURN count(c) as total_chunks
"""

        # Default: return graph statistics
        return """
MATCH (p:Project)
WITH count(p) as projects
MATCH (c:Chunk)
WITH projects, count(c) as chunks
MATCH (e:Entity)
RETURN projects, chunks, count(e) as entities
"""

    def generate_cypher(self, user_query: str) -> str:
        """Generate Cypher query from natural language"""
        print(f"\n🔍 Generating Cypher for: '{user_query}'")

        # Try Ollama first
        if self.ollama_available:
            cypher = self.generate_cypher_with_ollama(user_query)
            if cypher:
                print(f"   → LLM-generated query")
                return cypher

        # Fallback to templates
        cypher = self.generate_cypher_template(user_query)
        print(f"   → Template-based query")
        return cypher


# CLI for standalone testing
if __name__ == "__main__":
    generator = LLMQueryGenerator()

    test_questions = [
        "How many HVDC projects are there?",
        "How many SynCon projects?",
        "List all projects",
        "Show project types and counts",
        "How many entities are in the graph?"
    ]

    for question in test_questions:
        print("\n" + "=" * 60)
        cypher = generator.generate_cypher(question)
        print(f"Cypher:\n{cypher}")

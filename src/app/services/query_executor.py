"""
Query Executor and Answer Generator
Execute Cypher queries and generate natural language answers
"""
import json
import requests
from typing import Dict, List, Any, Optional
from pathlib import Path

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE, LLM_MODEL, OLLAMA_API_URL


class QueryExecutor:
    def __init__(self, neo4j_uri: str = None, neo4j_user: str = None,
                 neo4j_password: str = None, neo4j_database: str = None):
        if GraphDatabase is None:
            raise RuntimeError("neo4j package not installed")

        neo4j_uri = neo4j_uri or NEO4J_URI
        neo4j_user = neo4j_user or NEO4J_USER
        neo4j_password = neo4j_password or NEO4J_PASSWORD
        self.database = neo4j_database or NEO4J_DATABASE

        print(f"\n🔌 Initializing Query Executor...")

        # Connect to Neo4j
        if neo4j_password and neo4j_password.strip():
            self.driver = GraphDatabase.driver(neo4j_uri, auth=(neo4j_user, neo4j_password))
        else:
            self.driver = GraphDatabase.driver(neo4j_uri, auth=None)

        # LLM configuration
        self.llm_model = LLM_MODEL
        self.ollama_url = OLLAMA_API_URL
        self.ollama_available = self._check_ollama()

    def _check_ollama(self) -> bool:
        """Check if Ollama is available"""
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=5)
            return response.status_code == 200
        except:
            return False

    def close(self):
        """Close database connection"""
        if self.driver:
            self.driver.close()

    def _serialize_value(self, value):
        """Convert Neo4j types to JSON-serializable types"""
        from neo4j.graph import Node, Relationship, Path

        if isinstance(value, Node):
            return dict(value)  # Convert node to dict of properties
        elif isinstance(value, Relationship):
            return {"type": value.type, "properties": dict(value)}
        elif isinstance(value, Path):
            return {"nodes": [dict(n) for n in value.nodes],
                    "relationships": [r.type for r in value.relationships]}
        elif isinstance(value, list):
            return [self._serialize_value(v) for v in value]
        elif isinstance(value, dict):
            return {k: self._serialize_value(v) for k, v in value.items()}
        else:
            return value

    def execute_cypher(self, query: str) -> List[Dict]:
        """Execute a Cypher query and return results"""
        print(f"\n⚡ Executing Cypher query...")

        try:
            with self.driver.session(database=self.database) as session:
                result = session.run(query)
                records = []
                for record in result:
                    # Convert each record to a serializable dict
                    serialized_record = {}
                    for key, value in record.items():
                        serialized_record[key] = self._serialize_value(value)
                    records.append(serialized_record)

            print(f"   ✅ Query returned {len(records)} records")
            return records

        except Exception as e:
            print(f"   ❌ Query failed: {e}")
            return [{"error": str(e)}]

    def generate_answer_with_ollama(self, question: str, data: List[Dict]) -> Optional[str]:
        """Generate natural language answer using Ollama"""
        if not self.ollama_available:
            return None

        prompt = f"""You are a helpful assistant that answers questions about a knowledge graph.

User Question: {question}

Query Results (from Neo4j database):
{json.dumps(data, indent=2)}

Based on the query results above, provide a clear and concise answer to the user's question.
Be specific with numbers and details from the results.
If there are no results, explain that no matching data was found.

Answer:"""

        try:
            response = requests.post(
                self.ollama_url,
                json={
                    "model": self.llm_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.3,
                        "num_predict": 256
                    }
                },
                timeout=60
            )

            if response.status_code == 200:
                result = response.json()
                return result.get("response", "").strip()

        except Exception as e:
            print(f"   ⚠️ Ollama error: {e}")

        return None

    def generate_answer_template(self, question: str, data: List[Dict]) -> str:
        """Generate answer using templates (fallback)"""
        question_lower = question.lower()

        if not data:
            return "No data found for your query."

        if "error" in data[0]:
            return f"Query error: {data[0]['error']}"

        # Handle count queries
        if "count" in data[0] or "total" in str(data[0]).lower():
            # Find the count value
            for record in data:
                for key, value in record.items():
                    if isinstance(value, (int, float)):
                        entity_type = "items"
                        if "project" in question_lower:
                            entity_type = "projects"
                        elif "chunk" in question_lower:
                            entity_type = "chunks"
                        elif "entit" in question_lower:
                            entity_type = "entities"

                        # Check for specific type
                        for pt in ["HVDC", "SynCon", "OWF", "CCPP"]:
                            if pt.lower() in question_lower:
                                entity_type = f"{pt} projects"
                                break

                        return f"There are {int(value)} {entity_type} in the knowledge graph."

        # Handle list queries
        if len(data) > 1 or (len(data) == 1 and len(data[0]) > 2):
            result_lines = []
            for record in data[:10]:  # Limit to 10 results
                line_parts = []
                for key, value in record.items():
                    line_parts.append(f"{key}: {value}")
                result_lines.append(", ".join(line_parts))

            result_text = "\n".join([f"  - {line}" for line in result_lines])

            if len(data) > 10:
                result_text += f"\n  ... and {len(data) - 10} more"

            return f"Found {len(data)} results:\n{result_text}"

        # Single result
        if len(data) == 1:
            record = data[0]
            parts = [f"{k}: {v}" for k, v in record.items()]
            return "Result: " + ", ".join(parts)

        return f"Query returned: {json.dumps(data, indent=2)}"

    def generate_answer(self, question: str, data: List[Dict]) -> str:
        """Generate natural language answer from query results"""
        print(f"\n💬 Generating answer...")

        # Try Ollama first
        if self.ollama_available:
            answer = self.generate_answer_with_ollama(question, data)
            if answer:
                print(f"   → LLM-generated answer")
                return answer

        # Fallback to templates
        answer = self.generate_answer_template(question, data)
        print(f"   → Template-based answer")
        return answer

    def query_and_answer(self, question: str, cypher: str) -> Dict:
        """Execute query and generate answer"""
        # Execute the query
        data = self.execute_cypher(cypher)

        # Generate the answer
        answer = self.generate_answer(question, data)

        return {
            "question": question,
            "cypher": cypher,
            "data": data,
            "answer": answer
        }


# CLI for standalone testing
if __name__ == "__main__":
    from llm_query_generator import LLMQueryGenerator

    executor = QueryExecutor()
    generator = LLMQueryGenerator()

    test_questions = [
        "How many HVDC projects are there?",
        "How many SynCon projects?",
        "List all project types and counts",
    ]

    for question in test_questions:
        print("\n" + "=" * 60)
        print(f"Question: {question}")

        cypher = generator.generate_cypher(question)
        print(f"\nCypher: {cypher}")

        result = executor.query_and_answer(question, cypher)
        print(f"\nAnswer: {result['answer']}")

    executor.close()

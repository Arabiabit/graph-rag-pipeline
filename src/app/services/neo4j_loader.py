"""
Neo4j Knowledge Graph Loader
Loads entities, relations, and chunks into Neo4j
"""
import json
from pathlib import Path
from typing import Dict, List
from tqdm import tqdm

try:
    from neo4j import GraphDatabase
except ImportError:
    print("⚠️ neo4j package not installed. Run: pip install neo4j")
    GraphDatabase = None

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE, KNOWLEDGE_GRAPH_FILE


class Neo4jLoader:
    def __init__(self, uri: str = None, user: str = None, password: str = None, database: str = None):
        if GraphDatabase is None:
            raise RuntimeError("neo4j package not installed")

        uri = uri or NEO4J_URI
        user = user or NEO4J_USER
        password = password or NEO4J_PASSWORD
        self.database = database or NEO4J_DATABASE

        print(f"\n🔌 Connecting to Neo4j...")
        print(f"   URI: {uri}")
        print(f"   User: {user}")

        try:
            # Connect to Neo4j
            if password and password.strip():
                self.driver = GraphDatabase.driver(uri, auth=(user, password))
            else:
                self.driver = GraphDatabase.driver(uri, auth=None)

            # Test connection
            with self.driver.session(database=self.database) as session:
                result = session.run("RETURN 1 as test")
                result.single()

            print("   ✅ Connected successfully!")

        except Exception as e:
            print(f"   ❌ Connection failed: {e}")
            raise

    def close(self):
        """Close the database connection"""
        if self.driver:
            self.driver.close()

    def clear_database(self):
        """Clear all nodes and relationships from the database"""
        print("\n🗑️ Clearing existing data...")
        with self.driver.session(database=self.database) as session:
            session.run("MATCH (n) DETACH DELETE n")
        print("   ✅ Database cleared")

    def create_indexes(self):
        """Create indexes for better query performance"""
        print("\n📇 Creating indexes...")
        indexes = [
            "CREATE INDEX project_id IF NOT EXISTS FOR (p:Project) ON (p.id)",
            "CREATE INDEX project_type IF NOT EXISTS FOR (p:Project) ON (p.type)",
            "CREATE INDEX chunk_id IF NOT EXISTS FOR (c:Chunk) ON (c.id)",
            "CREATE INDEX entity_id IF NOT EXISTS FOR (e:Entity) ON (e.id)",
            "CREATE INDEX entity_type IF NOT EXISTS FOR (e:Entity) ON (e.type)",
        ]

        with self.driver.session(database=self.database) as session:
            for index_query in indexes:
                try:
                    session.run(index_query)
                except Exception as e:
                    pass  # Index might already exist

        print("   ✅ Indexes created")

    def load_projects(self, projects: Dict):
        """Load projects into Neo4j"""
        print(f"\n📁 Loading {len(projects)} projects...")

        with self.driver.session(database=self.database) as session:
            for project_id, project_data in tqdm(projects.items(), desc="Loading projects"):
                session.run(
                    """
                    MERGE (p:Project {id: $id})
                    SET p.type = $type
                    """,
                    id=project_id,
                    type=project_data.get("type", "Unknown")
                )

        print(f"   ✅ Loaded {len(projects)} projects")

    def load_chunks(self, chunks: List[str], chunks_data: List[Dict] = None):
        """Load chunks into Neo4j"""
        print(f"\n📄 Loading {len(chunks)} chunks...")

        # If we have full chunk data, use it
        chunk_lookup = {}
        if chunks_data:
            for chunk in chunks_data:
                chunk_lookup[chunk.get("chunk_id")] = chunk

        with self.driver.session(database=self.database) as session:
            for chunk_id in tqdm(chunks, desc="Loading chunks"):
                chunk_data = chunk_lookup.get(chunk_id, {})
                project_id = chunk_data.get("project_id", "Unknown")

                # Create chunk node
                session.run(
                    """
                    MERGE (c:Chunk {id: $id})
                    SET c.project_id = $project_id,
                        c.project_type = $project_type,
                        c.source_file = $source_file
                    """,
                    id=chunk_id,
                    project_id=project_id,
                    project_type=chunk_data.get("project_type", "Unknown"),
                    source_file=chunk_data.get("source_file", "")
                )

                # Create relationship to project
                if project_id != "Unknown":
                    session.run(
                        """
                        MATCH (c:Chunk {id: $chunk_id})
                        MATCH (p:Project {id: $project_id})
                        MERGE (c)-[:BELONGS_TO]->(p)
                        """,
                        chunk_id=chunk_id,
                        project_id=project_id
                    )

        print(f"   ✅ Loaded {len(chunks)} chunks")

    def load_entities(self, entities: Dict):
        """Load entities into Neo4j"""
        print(f"\n🏷️ Loading {len(entities)} entities...")

        with self.driver.session(database=self.database) as session:
            for entity_id, entity_data in tqdm(entities.items(), desc="Loading entities"):
                session.run(
                    """
                    MERGE (e:Entity {id: $id})
                    SET e.type = $type,
                        e.text = $text,
                        e.source_chunk = $source_chunk
                    """,
                    id=entity_id,
                    type=entity_data.get("type", "Unknown"),
                    text=entity_data.get("text", ""),
                    source_chunk=entity_data.get("source_chunk", "")
                )

        print(f"   ✅ Loaded {len(entities)} entities")

    def load_relations(self, relations: List[Dict]):
        """Load relations into Neo4j"""
        print(f"\n🔗 Loading {len(relations)} relations...")

        with self.driver.session(database=self.database) as session:
            for rel in tqdm(relations, desc="Loading relations"):
                rel_type = rel.get("type", "RELATED_TO")
                source = rel.get("source")
                target = rel.get("target")

                if not source or not target:
                    continue

                # Create generic relation
                session.run(
                    f"""
                    MATCH (a {{id: $source}})
                    MATCH (b {{id: $target}})
                    MERGE (a)-[r:{rel_type}]->(b)
                    """,
                    source=source,
                    target=target
                )

        print(f"   ✅ Loaded {len(relations)} relations")

    def get_existing_chunk_ids(self) -> set:
        """Get all existing chunk IDs from Neo4j"""
        with self.driver.session(database=self.database) as session:
            result = session.run("MATCH (c:Chunk) RETURN c.id as id")
            return {record["id"] for record in result}

    def load_knowledge_graph(self, kg: Dict, chunks_data: List[Dict] = None):
        """Load complete knowledge graph into Neo4j (incremental - only adds new data)"""
        print("\n" + "=" * 60)
        print("LOADING KNOWLEDGE GRAPH TO NEO4J (INCREMENTAL)")
        print("=" * 60)

        # Get existing chunks to avoid duplicates
        existing_chunks = self.get_existing_chunk_ids()
        print(f"\n📊 Existing chunks in database: {len(existing_chunks)}")

        # Filter to only new data
        new_chunks = [c for c in kg.get("chunks", []) if c not in existing_chunks]
        print(f"📥 New chunks to add: {len(new_chunks)}")

        if len(new_chunks) == 0:
            print("\n✅ No new data to add. Database is up to date!")
            self.print_statistics()
            return

        # Create indexes (safe to run multiple times)
        self.create_indexes()

        # Filter chunks_data to only new chunks
        new_chunks_data = None
        if chunks_data:
            new_chunks_data = [c for c in chunks_data if c.get("chunk_id") not in existing_chunks]

        # Filter relations to only those involving new chunks
        new_relations = [r for r in kg.get("relations", [])
                        if r.get("source") in new_chunks or r.get("target") in new_chunks]

        # Load only new data (MERGE ensures no duplicates)
        self.load_projects(kg.get("projects", {}))
        self.load_chunks(new_chunks, new_chunks_data)
        self.load_entities(kg.get("entities", {}))
        self.load_relations(new_relations)

        print(f"\n✅ Added {len(new_chunks)} new chunks to the database!")

        # Print statistics
        self.print_statistics()

    def print_statistics(self):
        """Print database statistics"""
        print("\n📊 Database Statistics:")

        with self.driver.session(database=self.database) as session:
            # Count nodes by label
            labels = ["Project", "Chunk", "Entity"]
            for label in labels:
                result = session.run(f"MATCH (n:{label}) RETURN count(n) as count")
                count = result.single()["count"]
                print(f"   {label}s: {count}")

            # Count relationships
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = result.single()["count"]
            print(f"   Relationships: {rel_count}")

            # Count by project type
            result = session.run(
                "MATCH (p:Project) RETURN p.type as type, count(p) as count ORDER BY count DESC"
            )
            print("\n   Projects by type:")
            for record in result:
                print(f"      {record['type']}: {record['count']}")

    def run_query(self, query: str) -> List[Dict]:
        """Run a Cypher query and return results"""
        with self.driver.session(database=self.database) as session:
            result = session.run(query)
            return [dict(record) for record in result]


# CLI for standalone testing
if __name__ == "__main__":
    import argparse
    from simple_extractor import SimpleExtractor
    from markdown_chunker import MarkdownChunker

    parser = argparse.ArgumentParser(description="Neo4j Loader")
    parser.add_argument("--clear", action="store_true", help="Clear database only")
    args = parser.parse_args()

    loader = Neo4jLoader()

    if args.clear:
        loader.clear_database()
    else:
        # Load knowledge graph
        extractor = SimpleExtractor()
        kg = extractor.load_knowledge_graph()

        if kg:
            # Load chunks data for additional info
            chunker = MarkdownChunker()
            chunks_data = chunker.load_chunks()

            loader.load_knowledge_graph(kg, chunks_data)

    loader.close()

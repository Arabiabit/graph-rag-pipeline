from relik import Relik
from neo4j import GraphDatabase

extractor = Relik()

# Example ingestion
def ingest_text(text, neo4j_driver: GraphDatabase.driver):
    entities, relations = extractor.extract(text)

    with neo4j_driver.session() as session:
        for e in entities:
            session.run("MERGE (n:Entity {id: $id, type: $type, text: $text})",
                        id=e["id"], type=e["type"], text=e["text"])
        for r in relations:
            session.run("""
            MATCH (a:Entity {id: $from_id})
            MATCH (b:Entity {id: $to_id})
            MERGE (a)-[rel:RELATION {type: $type}]->(b)
            """, from_id=r["from"], to_id=r["to"], type=r["type"])

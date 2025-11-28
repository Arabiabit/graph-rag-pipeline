from neo4j import GraphDatabase
from .config import settings


_driver = None


def get_driver():
global _driver
if _driver is None:
_driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
return _driver




def store_entities_relations(entities, relations):
drv = get_driver()
with drv.session() as session:
for e in entities:
session.run(
"MERGE (n:Entity {id:$id}) SET n.type=$type, n.text=$text",
id=e.get('id'), type=e.get('type'), text=e.get('text')
)
for r in relations:
session.run(
"MATCH (a:Entity {id:$src}) MATCH (b:Entity {id:$dst}) MERGE (a)-[rel:REL {type:$type}]->(b)",
src=r.get('src'), dst=r.get('dst'), type=r.get('type')
)




def run_cypher(query: str):
drv = get_driver()
with drv.session() as session:
res = session.run(query)
return [r.data() for r in res]
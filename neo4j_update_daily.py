import csv
import configparser
from neo4j import GraphDatabase

# -- Load config --------------------------------------------------------------
config = configparser.ConfigParser()
config.read("config.ini")

NEO4J_URI      = config["neo4j"]["uri"]
NEO4J_USER     = config["neo4j"]["user"]
NEO4J_PASSWORD = config["neo4j"]["password"]
NEO4J_DATABASE = config["neo4j"]["database"]

def connect_to_neo4j():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# -- Load sample data from CSV ------------------------------------------------
def load_lineage(path="sample_nodes.csv"):
    """Returns list of (src_table, tgt_table)."""
    with open(path, newline="", encoding="utf-8") as f:
        return [(row["src_table"], row["tgt_table"]) for row in csv.DictReader(f)]


def load_lineage_properties(path="sample_tasks_daily.csv"):
    """Returns list of (src_table, tgt_table, props_dict)."""
    results = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            src = row.pop("src_table")
            tgt = row.pop("tgt_table")
            # Cast numeric fields
            row["duration_seconds"] = float(row["duration_seconds"])
            row["cost_cny"]         = float(row["cost_cny"])
            results.append((src, tgt, row))
    return results

# -- Neo4j operations ---------------------------------------------------------
def clear_database():
    driver = connect_to_neo4j()
    with driver.session(database=NEO4J_DATABASE) as session:
        result = session.run("MATCH (n) RETURN n LIMIT 1")
        if result.peek():
            session.run("MATCH (n) DETACH DELETE n")
            print("All records deleted.")
        else:
            print("Database already empty.")
    driver.close()


def insert_tables(table_list):
    driver = connect_to_neo4j()
    with driver.session(database=NEO4J_DATABASE) as session:
        for table in table_list:
            parts = table.split(".")
            if len(parts) == 2:
                db_name, table_name = parts
                session.run(
                    "CREATE (t:Table {table_name: $table_name, db_name: $db_name, full_name: $full_name})",
                    table_name=table_name, db_name=db_name, full_name=table
                )
    driver.close()
    print(f"Inserted {len(table_list)} tables.")


def insert_lineage(lineage_list):
    """Create LINEAGE relationships between table nodes (no properties)."""
    driver = connect_to_neo4j()
    with driver.session(database=NEO4J_DATABASE) as session:
        for src, tgt in lineage_list:
            if src == tgt:
                continue
            session.run(
                """
                MATCH (src:Table {full_name: $src_table}),
                      (tgt:Table {full_name: $tgt_table})
                MERGE (src)-[:LINEAGE]->(tgt)
                """,
                src_table=src, tgt_table=tgt
            )
    driver.close()
    print(f"Inserted {len(lineage_list)} lineage relationships.")


def set_lineage_properties(lineage_properties_list):
    """Set task properties on existing LINEAGE relationships."""
    driver = connect_to_neo4j()
    with driver.session(database=NEO4J_DATABASE) as session:
        for src, tgt, props in lineage_properties_list:
            if src == tgt:
                continue
            session.run(
                """
                MATCH (src:Table {full_name: $src_table})-[r:LINEAGE]->(tgt:Table {full_name: $tgt_table})
                SET r += $props
                """,
                src_table=src, tgt_table=tgt, props=props
            )
    driver.close()
    print(f"Updated properties on {len(lineage_properties_list)} lineage relationships.")


# -- Main ---------------------------------------------------------------------
if __name__ == "__main__":
    lineage            = load_lineage()
    lineage_properties = load_lineage_properties()
    table_list         = list({src for src, _ in lineage} | {tgt for _, tgt in lineage})

    print("=== Clear database ===")
    clear_database()

    print("\n=== Insert table nodes ===")
    insert_tables(table_list)

    print("\n=== Insert lineage relationships ===")
    insert_lineage(lineage)

    print("\n=== Set lineage properties ===")
    set_lineage_properties(lineage_properties)

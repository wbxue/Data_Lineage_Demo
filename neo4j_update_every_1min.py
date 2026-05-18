import csv
import time
import configparser
from neo4j import GraphDatabase

# -- Load config --------------------------------------------------------------
config = configparser.ConfigParser()
config.read("config.ini")

NEO4J_URI      = config["neo4j"]["uri"]
NEO4J_USER     = config["neo4j"]["user"]
NEO4J_PASSWORD = config["neo4j"]["password"]
NEO4J_DATABASE = config["neo4j"]["database"]

INTERVAL_SECONDS = 60
CSV_PATH         = "sample_tasks_realtime.csv"

def connect_to_neo4j():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def load_task_runs(path=CSV_PATH):
    """Returns list of task run dicts from CSV."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = []
        for row in csv.DictReader(f):
            # Cast duration, leave empty strings as None
            row["duration_seconds"] = float(row["duration_seconds"]) if row["duration_seconds"] else None
            row["start_time"]       = row["start_time"]   or None
            row["end_time"]         = row["end_time"]     or None
            row["error_message"]    = row["error_message"] or None
            rows.append(row)
    return rows


def update_task_run_properties(task_runs):
    """Update LINEAGE relationship properties with latest task run status."""
    driver = connect_to_neo4j()
    updated = 0
    with driver.session(database=NEO4J_DATABASE) as session:
        for run in task_runs:
            props = {k: v for k, v in run.items() if k != "node_id" and v is not None}
            result = session.run(
                """
                MATCH ()-[r:LINEAGE {node_id: $node_id}]->()
                SET r += $props
                RETURN count(r) AS cnt
                """,
                node_id=run["node_id"], props=props
            )
            updated += result.single()["cnt"]
    driver.close()
    return updated


def run_once():
    task_runs = load_task_runs()
    updated   = update_task_run_properties(task_runs)
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Updated {updated} LINEAGE relationship(s).")


# -- Main loop ----------------------------------------------------------------
if __name__ == "__main__":
    print(f"Starting update loop (interval: {INTERVAL_SECONDS}s). Press Ctrl+C to stop.")
    while True:
        try:
            run_once()
        except Exception as e:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Error: {e}")
        time.sleep(INTERVAL_SECONDS)

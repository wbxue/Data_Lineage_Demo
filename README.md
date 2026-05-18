# 🔗 Neo4j Data Lineage Demo

> A demo project for importing table lineage and task metadata into Neo4j,
> with a periodic updater for real-time task run status.

---

## 📁 Project Structure

```
├── config.ini                   # Neo4j connection config
├── neo4j_update_daily.py        # One-time import: tables, lineage edges, properties
├── neo4j_update_every_1min.py   # Periodic updater for task run status (every 60s)
├── sample_nodes.csv             # Sample lineage edges (src_table → tgt_table)
├── sample_tasks_daily.csv       # Task metadata for each lineage edge (daily update)
└── sample_tasks_realtime.csv    # Real-time task run status (every 60s)
```

---

## ⚙️ Prerequisites & Configuration

```bash
pip install neo4j
```

Edit `config.ini` with your Neo4j connection details:

```ini
[neo4j]
uri      = bolt://localhost:7687
user     = neo4j
password = your_password
database = neo4j
```

---

## 📄 Data Files

### `sample_nodes.csv`
Lineage edges between tables. Contains two independent chains, each with a 5-node cycle.

| Column      | Description                        |
|-------------|------------------------------------|
| `src_table` | Source table (`schema.table_name`) |
| `tgt_table` | Target table                       |

### `sample_tasks_daily.csv`
Task metadata attached to each `LINEAGE` relationship in Neo4j.

| Column                   | Description                          |
|--------------------------|--------------------------------------|
| `src_table` / `tgt_table`| Edge identifier                      |
| `node_id`                | Unique task node ID                  |
| `task_name`              | Task name                            |
| `schedule_interval_type` | `DAY` / `MONTH`                      |
| `task_status`            | Last known status                    |
| `operator_type`          | `ODPS_SQL` / `ONE_SERVICE_SQL` / `SHELL` |
| `owner_name`             | Task owner                           |
| `project_name`           | Project the task belongs to          |
| `platform`               | Platform (e.g. `DATAPHIN`)           |
| `duration_seconds`       | Average task duration                |
| `cost_cny`               | Compute cost in CNY                  |

### `sample_tasks_realtime.csv`
Real-time task run records, refreshed periodically into Neo4j.

| Column             | Description                                  |
|--------------------|----------------------------------------------|
| `node_id`          | Matches `node_id` in lineage properties      |
| `task_name`        | Task name                                    |
| `run_status`       | `SUCCESS` / `FAILED` / `RUNNING` / `PENDING` |
| `start_time`       | Actual start time (empty if not started)     |
| `end_time`         | Actual end time (empty if not finished)      |
| `duration_seconds` | Actual or estimated duration                 |
| `error_message`    | Error detail if `FAILED`, otherwise empty    |
| `retry_count`      | Number of retries attempted                  |
| `triggered_by`     | `SCHEDULER` / `MANUAL`                       |
| `biz_date`         | Business date for the run                    |

---

## 🚀 Usage

**Step 1 — Initial import**

Clears the database, then imports all table nodes, lineage edges, and task properties:

```bash
python neo4j_update_daily.py
```

**Step 2 — Start the periodic updater**

Reads `sample_task_runs_realtime.csv` every 60 seconds and updates `LINEAGE` relationship properties:

```bash
python neo4j_update_every_1min.py
```

Press `Ctrl+C` to stop. To change the interval, edit `INTERVAL_SECONDS` in `neo4j_update_every_1min.py`.

---

## 🔍 Cypher Query Scenarios

### 1. Find the Dependency Path Between Two Tables
> Trace the full lineage path from one specific table to another.

```cypher
MATCH path = (start:Table {full_name: "qa.qa_orders_raw"})-[*]->(end:Table {full_name: "ads.ads_sales_report"})
RETURN path
```

---

### 2. Trace the Upstream Lineage of a Table (Multiple Levels)
> Find all upstream tables within 2 hops of a target table.

```cypher
MATCH path = (start:Table)-[*..2]->(end:Table {full_name: "ads.ads_sales_report"})
RETURN DISTINCT path
```

---

### 3. Trace the Direct Downstream Tasks of a Table
> Show which tasks and owners are directly consuming a given table.

```cypher
MATCH (start:Table {full_name: "dws.dws_sales_daily"})-[rel:LINEAGE]->(end:Table)
RETURN DISTINCT rel.task_name, rel.platform, rel.project_name, rel.owner_name
```

---


### 4. Query All Tasks Currently RUNNING
> Monitor which tasks are actively running across all lineage edges.

```cypher
MATCH (source)-[rel:LINEAGE]->(target)
WHERE rel.run_status = 'RUNNING'
RETURN DISTINCT
    rel.node_id    AS lineage_node_id,
    source         AS source_node,
    target         AS target_node,
    rel.run_status AS run_status
ORDER BY lineage_node_id
```

---

### 5. Find Which Tasks Are Causing a Table to Be Delayed
> Identify `FAILED` or `RUNNING` tasks in the upstream path of an important table.

```cypher
MATCH (start:Table)-[rels:LINEAGE*]->(end:Table {full_name: "ads.ads_sales_report"})
UNWIND rels AS rel
WITH DISTINCT rel
WHERE rel.run_status IN ['FAILED', 'RUNNING', 'INIT']
RETURN rel.task_name, rel.platform, rel.project_name, rel.owner_name, rel.run_status
```

---

### 6. Find Report Layer Tables Affected by a Specific Source
> Trace which report-layer tables are impacted when a source schema changes.

```cypher
MATCH (start:Table)
WHERE start.db_name = 'qa'
MATCH path = (start)-[*]->(end:Table)
WHERE end.db_name = 'report'
RETURN DISTINCT end.db_name, end.table_name
```

---

### 7. Find All Tables Before the ODS Layer
> Find raw/external source tables feeding into important downstream tables.

```cypher
MATCH path = (start:Table)-[*]->(end:Table)
WHERE end.full_name IN ['ads.ads_sales_report', 'ads.ads_member_report']
WITH start
WHERE NOT EXISTS((start)-[:DEPENDS_ON]->())
  AND NOT (start.db_name IN ['ods', 'dwd', 'dws', 'ads'])
MATCH path2 = (start)-[*..1]->(end:Table)
RETURN DISTINCT path2
```

---



### 8. Find Potential Cyclic Dependencies (Path View)
> Detect cycles in the upstream path of a target table and visualize as a graph.

```cypher
MATCH path = (start:Table)-[*]->(end:Table {full_name: "ods.ods_orders"})
WITH path, nodes(path) AS pathNodes
WITH path, pathNodes,
     REDUCE(s = [], x IN pathNodes | CASE WHEN x IN s THEN s ELSE s + x END) AS deduplicated
WHERE size(deduplicated) < size(pathNodes)
RETURN DISTINCT path
LIMIT 20
```

---

### 9. Find Potential Cyclic Dependencies (Table List View)
> Same as above but returns a flat list of table pairs involved in cycles.

```cypher
MATCH path = (start:Table)-[*]->(end:Table {full_name: "ods.ods_orders"})
WITH path, nodes(path) AS pathNodes
WITH path, pathNodes,
     nodes(path)[0].full_name  AS start_table,
     nodes(path)[-1].full_name AS end_table,
     REDUCE(s = [], x IN pathNodes | CASE WHEN x IN s THEN s ELSE s + x END) AS deduplicated
WHERE size(deduplicated) < size(pathNodes)
RETURN DISTINCT start_table, end_table
```

---

### 10. Find Task Cost by Task Name
> Look up the compute cost of a specific task.

```cypher
MATCH (start:Table)-[r:LINEAGE]->(end:Table)
WHERE r.task_name = "task_n_003"
RETURN r.task_name AS task_name, r.cost_cny AS cost_cny
LIMIT 1
```

---

### 11. Find Upstream Task Costs for a Target Table
> List all upstream tasks and their individual costs, sorted by cost descending.

```cypher
MATCH path = (start:Table)-[r*]->(end:Table {full_name: "ads.ads_sales_report"})
UNWIND r AS rel
WITH DISTINCT rel
RETURN rel.platform AS platform, rel.task_name AS task_name, rel.cost_cny AS cost_cny
ORDER BY cost_cny DESC
```

---

### 12. Find Total Upstream Compute Cost for a Target Table
> Sum up all upstream task costs to estimate the total pipeline cost.

```cypher
MATCH path = (start:Table)-[r*]->(end:Table {full_name: "ads.ads_sales_report"})
UNWIND r AS rel
WITH DISTINCT rel.task_name AS task_name, rel.cost_cny AS cost_cny
RETURN SUM(cost_cny) AS total_cost_cny
```

---

### 13. Find the Longest (Most Time-Consuming) Upstream Path
> Identify the critical path by finding the upstream route with the highest total duration.

```cypher
MATCH path = (start:Table)-[*]->(end:Table {full_name: "ads.ads_sales_report"})
WITH path, relationships(path) AS rels
WITH path, [r IN rels WHERE r.duration_seconds IS NOT NULL | r.duration_seconds] AS durations
WITH path, REDUCE(total = 0, d IN durations | total + d) AS totalDuration
ORDER BY totalDuration DESC
LIMIT 1
RETURN path, totalDuration
```

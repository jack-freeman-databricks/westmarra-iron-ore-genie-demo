# Databricks notebook source
# MAGIC %md
# MAGIC # Westmarra Iron: weekly snippet warm-up
# MAGIC Asks every Westmarra Genie Agent its sample questions and runs the saved SQL queries, so the Genie Ontology
# MAGIC snippet miner sees real usage of the curated agents, metric views and queries in the weeks before a demo.

# COMMAND ----------
import json, os, time
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
cfg = json.load(open(os.path.join(os.getcwd(), "warmup_config.json")))
log = []
for a in cfg["agents"]:
    for q in a["questions"]:
        try:
            m = w.genie.start_conversation_and_wait(a["space_id"], q)
            log.append((a["title"], q, str(m.status)))
        except Exception as e:  # noqa: BLE001
            log.append((a["title"], q, f"ERROR {str(e)[:120]}"))
        time.sleep(2)
for qid in cfg["query_ids"]:
    try:
        text = w.queries.get(qid).query_text
        r = w.statement_execution.execute_statement(statement=text, warehouse_id=cfg["warehouse_id"], wait_timeout="50s")
        log.append(("query", qid, str(r.status.state)))
    except Exception as e:  # noqa: BLE001
        log.append(("query", qid, f"ERROR {str(e)[:120]}"))
display(spark.createDataFrame(log, "source string, item string, status string"))

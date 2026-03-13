"""
Run the three evaluation scenarios from the assignment brief and persist all
traces to logs/.

Usage (from repo root):
    python scripts/run_test_queries.py

Output:
    logs/trace_test_1.json   – per-query structured trace
    logs/trace_test_2.json
    logs/trace_test_3.json
    logs/test_results_summary.json  – combined answers + metadata
"""

import json
import sys
from pathlib import Path

# Ensure repo root is on sys.path when running as a script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()

TEST_QUERIES = [
    {
        "session_id": "test_1",
        "label": "Test 1 — The Verification Challenge",
        "query": (
            "What is the total number of jobs reported in the Cyber Ireland 2022 report, "
            "and where exactly is this stated? Provide the exact page number and a verbatim quote."
        ),
    },
    {
        "session_id": "test_2",
        "label": "Test 2 — The Data Synthesis Challenge",
        "query": (
            "Compare the concentration of 'Pure-Play' cybersecurity firms in the South-West "
            "region against the National Average. Provide the exact figures and the source tables."
        ),
    },
    {
        "session_id": "test_3",
        "label": "Test 3 — The Forecasting Challenge",
        "query": (
            "Based on the 2022 baseline number of cybersecurity jobs and the stated 2030 job "
            "target in the report, calculate the required Compound Annual Growth Rate (CAGR) "
            "needed to reach that goal. Show your working."
        ),
    },
]


def main() -> None:
    import os

    pages_path = Path(os.getenv("PAGES_JSON", "./data/pages.json"))
    persist_dir = os.getenv("CHROMA_PERSIST_DIR", "./data/chromadb")

    if not pages_path.exists():
        print(
            f"ERROR: {pages_path} not found.\n"
            "Run the ETL pipeline first:\n"
            "  python -m etl.ingest\n"
        )
        sys.exit(1)

    from etl.vectorstore import VectorStore
    from agent.orchestrator import AgentOrchestrator

    print("[runner] Loading knowledge base …")
    with open(pages_path, encoding="utf-8") as fh:
        pages = json.load(fh)

    store = VectorStore(persist_dir=persist_dir)
    if not store.is_populated():
        print("ERROR: Vector store is empty. Run: python -m etl.ingest")
        sys.exit(1)

    orchestrator = AgentOrchestrator(store, pages)

    log_dir = Path(os.getenv("LOGS_DIR", "./logs"))
    log_dir.mkdir(parents=True, exist_ok=True)

    summary: dict = {"queries": []}

    for test in TEST_QUERIES:
        print(f"\n{'#' * 70}")
        print(f"  {test['label']}")
        print(f"{'#' * 70}")

        result = orchestrator.query(test["query"], session_id=test["session_id"])

        summary["queries"].append(
            {
                "session_id": test["session_id"],
                "label": test["label"],
                "query": test["query"],
                "answer": result["answer"],
                "trace_file": result["trace_file"],
                "steps_taken": len(result["trace"]["steps"]),
            }
        )

    # Write combined summary
    summary_path = log_dir / "test_results_summary.json"
    with open(summary_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, default=str)

    print(f"\n\n{'=' * 70}")
    print(f"All traces saved to {log_dir}/")
    print(f"Summary → {summary_path}")
    print("=" * 70)

    # Pretty-print answers
    for item in summary["queries"]:
        print(f"\n--- {item['label']} ---")
        print(item["answer"])


if __name__ == "__main__":
    main()

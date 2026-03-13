"""
Tool Executor — implements the four tools defined in agent/tools.py.

The calculate() implementation uses Python's ast module to parse expressions
into a safe subset of the AST, then walks the tree with an explicit allow-list
of operators and functions. This prevents code injection while supporting all
arithmetic needed for CAGR and ratio calculations.
"""

import ast
import math
import operator
from typing import Any


# ---------------------------------------------------------------------------
# Safe maths evaluator
# ---------------------------------------------------------------------------

_SAFE_OPERATORS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCTIONS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "pow": pow,
}


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError(f"Unsupported constant type: {type(node.value)}")
        return node.value

    if isinstance(node, ast.BinOp):
        op_fn = _SAFE_OPERATORS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        return op_fn(_eval_node(node.left), _eval_node(node.right))

    if isinstance(node, ast.UnaryOp):
        op_fn = _SAFE_OPERATORS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        return op_fn(_eval_node(node.operand))

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only simple function calls are supported.")
        fn = _SAFE_FUNCTIONS.get(node.func.id)
        if fn is None:
            raise ValueError(f"Unsupported function: {node.func.id}")
        args = [_eval_node(a) for a in node.args]
        return fn(*args)

    raise ValueError(f"Unsupported AST node: {type(node).__name__}")


def safe_calculate(expression: str) -> float:
    tree = ast.parse(expression.strip(), mode="eval")
    return _eval_node(tree.body)


# ---------------------------------------------------------------------------
# ToolExecutor
# ---------------------------------------------------------------------------


class ToolExecutor:
    """Dispatch tool calls from the agent to the appropriate implementation."""

    def __init__(self, vector_store, pages: list[dict[str, Any]]):
        self._vs = vector_store
        self._pages = pages
        self._page_index: dict[int, dict] = {p["page_num"]: p for p in pages}

    def execute(self, tool_name: str, tool_input: dict[str, Any]) -> Any:
        dispatch = {
            "search_knowledge_base": self._search_knowledge_base,
            "get_page_content": self._get_page_content,
            "calculate": self._calculate,
            "search_by_keyword": self._search_by_keyword,
        }
        fn = dispatch.get(tool_name)
        if fn is None:
            return {"error": f"Unknown tool: {tool_name}"}
        try:
            return fn(**tool_input)
        except Exception as exc:
            return {"error": str(exc), "tool": tool_name, "input": tool_input}

    # -----------------------------------------------------------------------
    # Tool implementations
    # -----------------------------------------------------------------------

    def _search_knowledge_base(
        self,
        query: str,
        n_results: int = 6,
        filter_type: str | None = None,
    ) -> dict:
        n_results = min(int(n_results), 12)
        results = self._vs.search(query, n_results=n_results, filter_type=filter_type)
        return {
            "total_found": len(results),
            "results": [
                {
                    "page_num": r["metadata"]["page_num"],
                    "chunk_type": r["metadata"]["chunk_type"],
                    "relevance": round(1 - r["distance"], 4),
                    "text": r["text"],
                }
                for r in results
            ],
        }

    def _get_page_content(self, page_number: int) -> dict:
        page = self._page_index.get(int(page_number))
        if page is None:
            return {"error": f"Page {page_number} not found. Document has {len(self._pages)} pages."}
        return {
            "page_num": page_number,
            "text": page.get("text", ""),
            "tables": [t.get("markdown", "") for t in page.get("tables", [])],
        }

    def _calculate(self, expression: str, description: str = "") -> dict:
        try:
            result = safe_calculate(expression)
            # Format nicely depending on magnitude
            if isinstance(result, float) and not result.is_integer():
                formatted = f"{result:.6f}"
                pct = f"{result * 100:.4f}%"
            else:
                formatted = str(int(result) if isinstance(result, float) and result.is_integer() else result)
                pct = None

            out: dict = {
                "expression": expression,
                "description": description,
                "result": result,
                "result_formatted": formatted,
            }
            if pct:
                out["result_as_percentage"] = pct
            return out
        except Exception as exc:
            return {"error": str(exc), "expression": expression}

    def _search_by_keyword(self, keyword: str, case_sensitive: bool = False) -> dict:
        matches: list[dict] = []
        search_kw = keyword if case_sensitive else keyword.lower()

        for page in self._pages:
            page_num = page["page_num"]

            # Search narrative text
            text = page.get("text", "")
            haystack = text if case_sensitive else text.lower()
            idx = haystack.find(search_kw)
            if idx != -1:
                start = max(0, idx - 150)
                end = min(len(text), idx + len(keyword) + 150)
                matches.append(
                    {
                        "page_num": page_num,
                        "chunk_type": "text",
                        "context": "…" + text[start:end] + "…",
                    }
                )

            # Search tables
            for t_idx, table in enumerate(page.get("tables", [])):
                md = table.get("markdown", "")
                haystack_md = md if case_sensitive else md.lower()
                if search_kw in haystack_md:
                    matches.append(
                        {
                            "page_num": page_num,
                            "chunk_type": "table",
                            "table_index": t_idx,
                            "context": md[:800],
                        }
                    )

        return {
            "keyword": keyword,
            "total_matches": len(matches),
            "matches": matches[:15],  # cap to avoid overwhelming the context window
        }

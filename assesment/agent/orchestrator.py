import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import anthropic
from dotenv import load_dotenv

from agent.tools import TOOLS
from agent.tool_executor import ToolExecutor

load_dotenv()

_MODEL = "claude-sonnet-4-6"
_MAX_TOKENS = 4096
_MAX_STEPS = 25

_SYSTEM_PROMPT = """You are a precise research analyst with exclusive access to the Cyber Ireland 2022 "State of the Cyber Security Sector in Ireland" report.

RULES:
1. Answer only from document evidence — never from prior training knowledge.
2. For EVERY factual claim, state the exact page number(s) and, where possible, quote the relevant sentence verbatim.
3. For ANY arithmetic (ratios, percentages, CAGR, totals), call the `calculate` tool. Never compute numbers yourself.
4. If your first search does not find the answer, rephrase the query and search again. Try searching for tables specifically when looking for numerical data.
5. Structure your final response:
   - Direct answer (the number / conclusion)
   - Supporting evidence with page citations
   - Methodology note (for calculations)
"""


class AgentOrchestrator:
    def __init__(
        self,
        vector_store,
        pages: list[dict[str, Any]],
        log_dir: str = "./logs",
    ):
        # Client is created lazily so the server starts even without an API key.
        # A clear error is raised at query time if the key is missing.
        self._executor = ToolExecutor(vector_store, pages)
        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(parents=True, exist_ok=True)

    def _get_client(self) -> anthropic.Anthropic:
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        if not api_key or api_key == "your_anthropic_api_key_here":
            raise EnvironmentError(
                "ANTHROPIC_API_KEY is not set. "
                "Add your key to the .env file and restart."
            )
        return anthropic.Anthropic(api_key=api_key)

    def query(self, user_query: str, session_id: str | None = None) -> dict[str, Any]:
        client = self._get_client()

        if not session_id:
            session_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

        trace: dict[str, Any] = {
            "session_id": session_id,
            "query": user_query,
            "timestamp": datetime.now().isoformat(),
            "model": _MODEL,
            "steps": [],
            "final_answer": None,
        }

        messages: list[dict] = [{"role": "user", "content": user_query}]
        final_answer = ""

        print(f"\n{'=' * 70}")
        print(f"[Agent] Query: {user_query}")
        print(f"{'=' * 70}")

        for step_num in range(1, _MAX_STEPS + 1):
            response = client.messages.create(
                model=_MODEL,
                max_tokens=_MAX_TOKENS,
                system=_SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )

            step: dict[str, Any] = {
                "step": step_num,
                "stop_reason": response.stop_reason,
                "tool_calls": [],
            }

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                for block in response.content:
                    if hasattr(block, "text"):
                        final_answer += block.text
                step["final_text"] = final_answer
                trace["steps"].append(step)
                print(f"\n[Agent] Final answer:\n{final_answer}")
                break

            elif response.stop_reason == "tool_use":
                tool_results: list[dict] = []

                for block in response.content:
                    if block.type != "tool_use":
                        continue

                    tool_name = block.name
                    tool_input = block.input

                    print(f"\n[Step {step_num}] Tool: {tool_name}")
                    print(f"  Input: {json.dumps(tool_input)[:200]}")

                    result = self._executor.execute(tool_name, tool_input)
                    print(f"  Result preview: {json.dumps(result)[:300]}")

                    step["tool_calls"].append({
                        "tool": tool_name,
                        "input": tool_input,
                        "output": result,
                    })

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, default=str),
                    })

                trace["steps"].append(step)
                messages.append({"role": "user", "content": tool_results})

            else:
                step["unexpected_stop"] = response.stop_reason
                trace["steps"].append(step)
                break

        trace["final_answer"] = final_answer

        trace_path = self._log_dir / f"trace_{session_id}.json"
        with open(trace_path, "w", encoding="utf-8") as fh:
            json.dump(trace, fh, indent=2, default=str)

        return {
            "answer": final_answer,
            "session_id": session_id,
            "trace": trace,
            "trace_file": str(trace_path),
        }

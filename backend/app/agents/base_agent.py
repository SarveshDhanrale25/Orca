import asyncio
import json
import logging
from pathlib import Path
from app.llm.client import llm, LLMError
from app.llm.tool_registry import schemas_for, call_tool

log = logging.getLogger("orca.agent")
PROMPT_DIR = Path(__file__).resolve().parent.parent / "llm" / "prompts"
TOOL_TIMEOUT_S = 8


def load_prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")


class BaseAgent:
    name = "base"
    prompt_file = "base"
    allowed_tools: list[str] = []
    max_steps = 4

    async def _run_tool(self, name: str, args: dict) -> dict:
        if name not in self.allowed_tools:
            return {"error": f"tool '{name}' not allowed for {self.name}"}
        try:
            return await asyncio.wait_for(asyncio.to_thread(call_tool, name, **args), TOOL_TIMEOUT_S)
        except Exception as e:
            return {"error": f"{name} failed: {type(e).__name__}"}

    async def run(self, user_message: str) -> dict:
        """Returns {"text": str, "tool_results": [{"tool","args","result"}]}."""
        messages = [{"role": "system", "content": load_prompt(self.prompt_file)},
                    {"role": "user", "content": user_message}]
        tools = schemas_for(self.allowed_tools)
        results: list[dict] = []

        for _ in range(self.max_steps):
            msg = await llm.chat(messages, tools=tools)
            if not msg.tool_calls:
                return {"text": (msg.content or "").strip(), "tool_results": results}

            messages.append({
                "role": "assistant", "content": msg.content or "",
                "tool_calls": [{"id": tc.id, "type": "function",
                                "function": {"name": tc.function.name,
                                             "arguments": tc.function.arguments}}
                               for tc in msg.tool_calls]})

            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = await self._run_tool(tc.function.name, args)
                results.append({"tool": tc.function.name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_call_id": tc.id,
                                 "content": json.dumps(result)})

        raise LLMError(f"{self.name}: exceeded {self.max_steps} tool steps")
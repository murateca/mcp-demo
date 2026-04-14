"""
MCP Demo Host — Ollama variant

Same architecture as host.py but uses a local Ollama model instead of Claude.
The MCP server (server.py) and mcp.json are identical — only the LLM call changes.

Requires:
  pip install ollama
  ollama pull llama3.2   (or any tool-capable model)
"""

import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

CONFIG_PATH = Path(__file__).parent.parent / "mcp.json"
load_dotenv(CONFIG_PATH.parent / ".env")

# Any Ollama model with tool-calling support
OLLAMA_MODEL = "llama3.2"


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return json.load(f)


def server_params_from_config(name: str, cfg: dict) -> StdioServerParameters:
    root = CONFIG_PATH.parent
    args = [str(root / a) if not Path(a).is_absolute() else a for a in cfg.get("args", [])]
    return StdioServerParameters(command=cfg["command"], args=args, env=None)


def to_ollama_schema(mcp_tools: list) -> list[dict]:
    """
    Convert MCP tool descriptors to Ollama's tool format.

    MCP / Anthropic uses:          Ollama / OpenAI uses:
      "input_schema": { ... }   →    "parameters": { ... }
    Everything else (name, description, properties) is identical.
    """
    tools = []
    for t in mcp_tools:
        tools.append({
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.inputSchema,   # same JSON Schema, different key name
            },
        })
    return tools


async def run_query(query: str, servers: dict) -> None:
    client = ollama.Client()

    print(f"\n{'='*60}")
    print(f"  Query: {query}")
    print(f"{'='*60}")

    all_tools: list[dict] = []
    tool_to_session: dict[str, object] = {}
    sessions = {}

    for name, params in servers.items():
        ctx = stdio_client(params)
        read, write = await ctx.__aenter__()
        session_ctx = ClientSession(read, write)
        session = await session_ctx.__aenter__()
        await session.initialize()

        tools_response = await session.list_tools()
        ollama_tools = to_ollama_schema(tools_response.tools)
        all_tools.extend(ollama_tools)

        for t in tools_response.tools:
            tool_to_session[t.name] = session

        sessions[name] = (session, session_ctx, ctx)
        print(f"[Host] Connected to '{name}'")
        for t in tools_response.tools:
            print(f"         • {t.name}: {(t.description or '').splitlines()[0]}")

    print()

    try:
        messages = [{"role": "user", "content": query}]

        while True:
            response = client.chat(
                model=OLLAMA_MODEL,
                messages=messages,
                tools=all_tools,
            )

            msg = response.message

            if msg.content:
                print(f"[{OLLAMA_MODEL}]", msg.content)

            if not msg.tool_calls:
                break

            # Append the assistant turn (with tool_calls) before results
            messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": msg.tool_calls})

            for tool_call in msg.tool_calls:
                name = tool_call.function.name
                args = tool_call.function.arguments  # already a dict in ollama SDK

                session = tool_to_session[name]
                print(f"[Host]   → calling '{name}' with {json.dumps(args)}")

                result = await session.call_tool(name, args)
                result_text = (
                    result.content[0].text
                    if result.content and hasattr(result.content[0], "text")
                    else str(result.content)
                )

                print(f"[Server] ← {result_text}")

                messages.append({
                    "role": "tool",
                    "content": result_text,
                    **({"is_error": True} if result.isError else {}),
                })

    finally:
        for name, (session, session_ctx, ctx) in sessions.items():
            await session_ctx.__aexit__(None, None, None)
            await ctx.__aexit__(None, None, None)

    print(f"\n{'='*60}\n")


async def main() -> None:
    config = load_config()
    servers = {
        name: server_params_from_config(name, cfg)
        for name, cfg in config.get("mcpServers", {}).items()
    }

    if len(sys.argv) > 1:
        await run_query(" ".join(sys.argv[1:]), servers)
        return

    demo_queries = [
        "What is (123 * 456) + (789 / 3)?",
        "What's the weather in Istanbul and Tokyo?",
    ]
    for query in demo_queries:
        await run_query(query, servers)
        await asyncio.sleep(0.5)


if __name__ == "__main__":
    asyncio.run(main())

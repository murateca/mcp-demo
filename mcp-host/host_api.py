"""
MCP Demo Host

Reads mcp.json from the project root to discover which MCP servers to connect to,
then uses Claude to answer user queries by invoking the tools those servers expose.

Architecture:
  mcp.json  ←  declares servers + how to launch them
      ↓
  MCP Host  ←  reads config, spawns servers, discovers tools
      ↓
  Claude API  ←  receives query + tool schemas, returns tool_use blocks
      ↓
  MCP Client  ←  calls tools on the appropriate server via stdio
      ↓
  MCP Server  ←  executes the tool, returns result
      ↓
  Claude API  ←  receives result, generates final answer
"""

import asyncio
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

import anthropic
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Config file is always resolved relative to the project root (one level up from this file)
CONFIG_PATH = Path(__file__).parent.parent / "mcp.json"

# Load .env from the project root
load_dotenv(CONFIG_PATH.parent / ".env")

CLAUDE_MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 4096


def load_config() -> dict:
    """Load mcp.json and return the parsed config."""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Config file not found: {CONFIG_PATH}")
    with open(CONFIG_PATH) as f:
        return json.load(f)


def server_params_from_config(name: str, cfg: dict) -> StdioServerParameters:
    """Build StdioServerParameters from a single mcpServers entry."""
    command = cfg["command"]
    args = cfg.get("args", [])

    # Resolve relative paths in args against the project root
    root = CONFIG_PATH.parent
    resolved_args = [
        str(root / a) if not Path(a).is_absolute() else a
        for a in args
    ]

    return StdioServerParameters(command=command, args=resolved_args, env=None)


def build_tool_schema(mcp_tools: list) -> list[dict]:
    """Convert MCP tool descriptors to the Anthropic tools format."""
    return [
        {
            "name": t.name,
            "description": t.description or "",
            "input_schema": t.inputSchema,
        }
        for t in mcp_tools
    ]


async def run_query(query: str, servers: dict) -> None:
    """
    Send a query to Claude, executing tool calls across all configured MCP servers.
    `servers` maps server name → StdioServerParameters.
    """
    client = anthropic.Anthropic()

    print(f"\n{'='*60}")
    print(f"  Query: {query}")
    print(f"{'='*60}")

    # Connect to every server listed in mcp.json and collect their tools
    all_tools: list[dict] = []
    tool_to_server: dict[str, tuple] = {}  # tool name → (read, write, session)

    sessions = {}
    contexts = []

    for name, params in servers.items():
        ctx = stdio_client(params)
        read, write = await ctx.__aenter__()
        session_ctx = ClientSession(read, write)
        session = await session_ctx.__aenter__()
        await session.initialize()

        tools_response = await session.list_tools()
        tools = build_tool_schema(tools_response.tools)
        all_tools.extend(tools)

        for t in tools:
            tool_to_server[t["name"]] = session

        sessions[name] = (session, session_ctx, ctx)
        print(f"[Host] Connected to '{name}'")
        for t in tools:
            print(f"         • {t['name']}: {t['description'].splitlines()[0]}")

    print()
    print("[Host] Sending to Claude:")
    print(f"         query : {query}")
    print(f"         tools : {json.dumps(all_tools, indent=10)}")
    print()

    try:
        messages = [{"role": "user", "content": query}]

        # Agentic loop: keep going until Claude stops requesting tools
        while True:
            response = client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=MAX_TOKENS,
                tools=all_tools,
                messages=messages,
            )

            text_parts = [b.text for b in response.content if b.type == "text"]
            tool_uses = [b for b in response.content if b.type == "tool_use"]

            if text_parts:
                print("[Claude]", " ".join(text_parts))

            if response.stop_reason == "end_turn" or not tool_uses:
                break

            tool_results = []
            for tool_use in tool_uses:
                session = tool_to_server[tool_use.name]
                print(f"[Host]   → calling '{tool_use.name}' with {json.dumps(tool_use.input)}")

                result = await session.call_tool(tool_use.name, tool_use.input)
                result_text = (
                    result.content[0].text
                    if result.content and hasattr(result.content[0], "text")
                    else str(result.content)
                )

                print(f"[Server] ← {result_text}")
                tool_result: dict = {
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": result_text,
                }
                if result.isError:
                    tool_result["is_error"] = True
                tool_results.append(tool_result)

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

    finally:
        # Clean up all server connections
        for name, (session, session_ctx, ctx) in sessions.items():
            await session_ctx.__aexit__(None, None, None)
            await ctx.__aexit__(None, None, None)

    print(f"\n{'='*60}\n")


async def main() -> None:
    config = load_config()
    mcp_servers = config.get("mcpServers", {})

    if not mcp_servers:
        print("No servers defined in mcp.json.")
        return

    servers = {
        name: server_params_from_config(name, cfg)
        for name, cfg in mcp_servers.items()
    }

    if len(sys.argv) > 1:
        await run_query(" ".join(sys.argv[1:]), servers)
        return

    demo_queries = [
        "What is (123 * 456) + (789 / 3)?",
        "What's the weather in Istanbul and Tokyo?",
        "Read the file at ~/Desktop/demo.txt and summarize it.",
    ]
    for query in demo_queries:
        await run_query(query, servers)
        await asyncio.sleep(0.5)


if __name__ == "__main__":
    asyncio.run(main())

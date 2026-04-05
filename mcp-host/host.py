"""
MCP Demo Host — Claude Code variant

Uses the Claude Agent SDK, which runs through your local Claude Code CLI.
No ANTHROPIC_API_KEY needed — it uses your Claude Code Pro subscription.

The MCP servers are read from mcp.json at the project root, same as before.
The Agent SDK passes them directly to Claude, which discovers and calls the
tools exactly as the API-based host does.
"""

import json
import sys
from pathlib import Path

import anyio
from claude_agent_sdk import query, ClaudeAgentOptions, ResultMessage

CONFIG_PATH = Path(__file__).parent.parent / "mcp.json"


def load_mcp_servers() -> dict:
    """Read mcpServers from mcp.json and resolve relative arg paths."""
    with open(CONFIG_PATH) as f:
        config = json.load(f)

    root = CONFIG_PATH.parent
    servers = {}
    for name, cfg in config.get("mcpServers", {}).items():
        resolved_args = [
            str(root / a) if not Path(a).is_absolute() else a
            for a in cfg.get("args", [])
        ]
        servers[name] = {"command": cfg["command"], "args": resolved_args}

    return servers


async def run_query(prompt: str, mcp_servers: dict) -> None:
    print(f"\n{'='*60}")
    print(f"  Query: {prompt}")
    print(f"{'='*60}")
    print(f"[Host] MCP servers: {list(mcp_servers.keys())}\n")

    options = ClaudeAgentOptions(
        mcp_servers=mcp_servers,
        permission_mode="bypassPermissions",
    )

    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            print(f"[Claude] {message.result}")

    print(f"\n{'='*60}\n")


async def main() -> None:
    mcp_servers = load_mcp_servers()

    if len(sys.argv) > 1:
        await run_query(" ".join(sys.argv[1:]), mcp_servers)
        return

    demo_queries = [
        "What is (123 * 456) + (789 / 3)?",
        "What's the weather in Istanbul and Tokyo?",
        "Read the file at ~/Desktop/demo.txt and summarize it.",
    ]
    for q in demo_queries:
        await run_query(q, mcp_servers)


if __name__ == "__main__":
    anyio.run(main)

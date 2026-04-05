# MCP Demo

A minimal demonstration of the **Model Context Protocol (MCP)** architecture, showing how an MCP Host, MCP Server, and tools interact with Claude.

## Architecture

```
  mcp.json          ← declares which servers to connect to and how to launch them
      ↓
┌─────────────────────────────────────────────────────────┐
│                       MCP Host                          │
│                      (host.py)                          │
│                                                         │
│  User Query ──► Claude API (claude-sonnet-4-6)          │
│                      │                                  │
│              tool_use blocks                            │
│                      │                                  │
│              MCP Client (stdio)                         │
└──────────────────────┬──────────────────────────────────┘
                       │ stdio transport (subprocess)
┌──────────────────────▼──────────────────────────────────┐
│                      MCP Server                         │
│                      (server.py)                        │
│                                                         │
│   ┌─────────────┐  ┌─────────────┐  ┌───────────────┐  │
│   │ calculator  │  │ get_weather │  │   read_file   │  │
│   └─────────────┘  └─────────────┘  └───────────────┘  │
└─────────────────────────────────────────────────────────┘
```

**Flow:**
1. Host reads `mcp.json` to know which servers to launch and how
2. Host spawns each server as a stdio subprocess and calls `list_tools()`
3. Host sends the user query + collected tool schemas to Claude
4. Claude responds with `tool_use` blocks (which tool to call and with what args)
5. Host routes each tool call to the correct server via `call_tool()`
6. Tool results are fed back to Claude
7. Claude produces the final answer
8. Steps 4–7 repeat until Claude stops requesting tools (`end_turn`)

## Project Structure

```
mcp-demo/
├── mcp.json              # Config — binds the host to servers and tools
├── mcp-server/
│   ├── server.py         # MCP server — defines and exposes tools
│   └── requirements.txt
└── mcp-host/
    ├── host.py           # MCP host — reads mcp.json, drives Claude
    └── requirements.txt
```

## mcp.json — the binding config

`mcp.json` is the central config file that tells the host which MCP servers exist, how to launch them, and where they live. The host reads this file at startup — no server paths are hardcoded.

```json
{
  "mcpServers": {
    "demo-server": {
      "command": "python3",
      "args": ["mcp-server/server.py"],
      "description": "Demo MCP server exposing calculator, get_weather and read_file tools"
    }
  }
}
```

To add a new server, add an entry here. No changes to `host.py` are needed.

## Tools

| Tool | Description | Example input |
|------|-------------|---------------|
| `calculator` | Evaluates a math expression | `"2 ** 10 + 5 * 3"` |
| `get_weather` | Returns mock weather for a city | `"Istanbul"` |
| `read_file` | Reads a file from the filesystem | `"~/Desktop/notes.txt"` |

## Setup

**Prerequisites:** Python 3.10+ and the [Claude Code CLI](https://claude.ai/code) installed and logged in.

```bash
# Enter the project
cd mcp-demo

# Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
pip install claude-agent-sdk anyio mcp[cli]
```

No API key needed — the host uses your Claude Code Pro subscription via the local CLI.

## Running the Demo

```bash
# Run all 3 built-in example queries
python mcp-host/host.py

# Or ask a custom question
python mcp-host/host.py "What is 2 to the power of 10, and what's the weather in Tokyo?"
```

**Example output:**
```
============================================================
  Query: What is (123 * 456) + (789 / 3)?
============================================================
[Host] MCP servers: ['demo-server']

[Claude] (123 × 456) + (789 / 3) = 56,351
============================================================
```

## Alternative hosts

| File | Requires | Notes |
|------|----------|-------|
| `host.py` | Claude Code Pro (CLI) | Default — no API key |
| `host_api.py` | `ANTHROPIC_API_KEY` in `.env` | Direct Anthropic API |
| `host_ollama.py` | Ollama running locally | Fully local / offline |

## How It Works

### `mcp.json`

The single source of truth for server bindings. Each entry under `mcpServers` has:
- `command` — the executable to run (e.g. `python3`, `node`)
- `args` — arguments passed to the command (relative paths are resolved from the project root)
- `description` — human-readable label (optional)

### MCP Server (`mcp-server/server.py`)

Uses [FastMCP](https://github.com/modelcontextprotocol/python-sdk) — the high-level Python MCP server framework. Each tool is a plain Python function decorated with `@mcp.tool()`. FastMCP handles protocol, schema generation, and stdio transport automatically.

```python
@mcp.tool()
def calculator(expression: str) -> str:
    """Evaluate a mathematical expression."""
    ...
```

### MCP Host (`mcp-host/host.py`)

1. Reads `mcp.json` and builds `StdioServerParameters` for each entry
2. Connects to every server, calls `list_tools()` to discover their tools
3. Builds a `tool_name → session` routing map so tool calls go to the right server
4. Runs an **agentic loop**: sends messages to Claude → routes tool calls via `call_tool()` → appends results → repeats until `stop_reason == "end_turn"`

## Key MCP Concepts

| Concept | Description |
|---------|-------------|
| `mcp.json` | Config file that binds the host to one or more servers |
| **Transport** | How host and server communicate — this demo uses `stdio` (subprocess pipes) |
| **Session** | The stateful connection between host and a single server |
| `list_tools` | Host discovers what tools a server exposes |
| `call_tool` | Host executes a specific tool on a specific server |
| **Agentic loop** | Multi-turn cycle where Claude can call multiple tools before giving a final answer |

## Further Reading

- [Model Context Protocol specification](https://modelcontextprotocol.io)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Anthropic tool use docs](https://docs.anthropic.com/en/docs/tool-use)

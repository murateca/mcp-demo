"""
MCP Demo Server
Exposes 3 simple tools via the Model Context Protocol:
  - calculator: evaluate a math expression
  - get_weather: return mock weather data for a city
  - read_file: read a file's contents from the filesystem
"""

import os
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("demo-server")


@mcp.tool()
def calculator(expression: str) -> str:
    """
    Evaluate a mathematical expression and return the result.
    Supports +, -, *, /, ** and standard Python math.
    Example: expression='2 ** 10 + 5 * 3'
    """
    # Restrict to safe math evaluation
    allowed = set("0123456789+-*/(). ")
    if not all(c in allowed for c in expression):
        return f"Error: expression contains invalid characters. Only digits and +-*/().** are allowed."
    try:
        result = eval(expression, {"__builtins__": {}}, {})  # noqa: S307
        return f"{expression} = {result}"
    except Exception as e:
        return f"Error evaluating '{expression}': {e}"


@mcp.tool()
def get_weather(city: str) -> str:
    """
    Return current weather for a city (mock data for demo purposes).
    Example: city='Istanbul'
    """
    mock_data: dict[str, dict] = {
        "istanbul": {"temp": 18, "condition": "Partly Cloudy", "humidity": 65},
        "london":   {"temp": 12, "condition": "Rainy",         "humidity": 82},
        "new york": {"temp": 22, "condition": "Sunny",         "humidity": 55},
        "tokyo":    {"temp": 25, "condition": "Clear",         "humidity": 60},
        "paris":    {"temp": 15, "condition": "Overcast",      "humidity": 70},
    }
    key = city.strip().lower()
    if key in mock_data:
        d = mock_data[key]
        return (
            f"Weather in {city.title()}: {d['condition']}, "
            f"{d['temp']}°C, Humidity: {d['humidity']}%"
        )
    return f"No weather data available for '{city}'. Try: Istanbul, London, New York, Tokyo, Paris."


@mcp.tool()
def read_file(path: str) -> str:
    """
    Read and return the contents of a text file.
    Example: path='/tmp/notes.txt'
    """
    path = os.path.expanduser(path)
    if not os.path.isfile(path):
        return f"Error: file not found at '{path}'."
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        size = len(content)
        if size > 4000:
            return content[:4000] + f"\n... (truncated, {size} chars total)"
        return content
    except Exception as e:
        return f"Error reading file: {e}"


if __name__ == "__main__":
    mcp.run(transport="stdio")

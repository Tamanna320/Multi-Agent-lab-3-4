"""
Lab 3.1 — mcp_server.py
========================
Your task: implement a minimal MCP server that exposes one tool and one
resource via stdio transport so the agent client can connect.

Why one tool?
-------------
The MCP server is the shared file layer in the Week 3 pipeline. The Coder
agent writes files using its own direct write_file and exec_python tools
(carried forward from Week 1). The QA agent needs to read those files without
importing the Coder's tools directly. read_file on this server is the bridge.

Tool to register
----------------
read_file
   - Reads a file from the project_files/ directory.
   - Input schema:  { "path": <string> }  e.g. "utils.py"
   - On success: return file contents as a TextContent block.
   - On error: return TextContent with text starting "ERROR:". Never raise.

Resource to expose
------------------
   URI:         file://project/listing
   Name:        Project Directory Listing
   MIME type:   text/plain
   Content:     newline-separated filenames in project_files/

Steps
-----
1. Create Server("lab3-mcp-server") and assign to `server`.
2. Register list_tools handler -- one Tool with a JSON Schema inputSchema.
3. Register call_tool handler -- dispatch to _read_file or return error.
4. Register list_resources handler -- return the directory listing resource.
5. Register read_resource handler -- return directory listing as a string.
6. Implement _read_file(path) with path traversal protection.

Do NOT change main() at the bottom.
"""

import asyncio
import pathlib
import sys
from typing import Any

import mcp.server.stdio
import mcp.types as types
from mcp.server import Server
from mcp.server.models import InitializationOptions

# ---------------------------------------------------------------------------
# Constants -- do not change this block
# ---------------------------------------------------------------------------
import os as _os
_here = pathlib.Path(__file__).resolve().parent
_candidate = _here / "project_files"
if not _candidate.exists():
    _candidate = _here.parent / "project_files"
PROJECT_DIR = pathlib.Path(_os.environ.get("LAB31_PROJECT_DIR", str(_candidate)))

# ---------------------------------------------------------------------------
# Compatibility helpers for mcp 1.x and mcp 2.x
# ---------------------------------------------------------------------------
if not hasattr(types.Tool, "inputSchema"):
    class _CompatTool(types.Tool):
        """Exposes .inputSchema on mcp 2.x where the field was renamed to input_schema."""

        @property
        def inputSchema(self) -> dict[str, Any]:
            return self.input_schema
else:
    _CompatTool = types.Tool


class _CompatResult:
    """Thin wrapper exposing .root to match mcp 1.x ServerResult structure."""

    def __init__(self, root: Any) -> None:
        self.root = root


# ---------------------------------------------------------------------------
# TODO 2 -- list_tools handler
# ---------------------------------------------------------------------------
async def list_tools() -> list[types.Tool]:
    """Advertise the read_file tool with a valid JSON Schema inputSchema."""
    return [
        _CompatTool(
            name="read_file",
            description="Reads a file from the project_files directory.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative filename inside project_files/",
                    }
                },
                "required": ["path"],
            },
        )
    ]


# ---------------------------------------------------------------------------
# TODO 3 -- call_tool handler
# ---------------------------------------------------------------------------
async def call_tool(
    name: str, arguments: dict[str, Any] | None
) -> list[types.TextContent]:
    """Dispatch MCP tool invocations via stdio protocol and log to stderr."""
    # Log to stderr so stdout remains clean for MCP JSON-RPC frames.
    print(
        f"[MCP Server] call_tool: name={name!r}, arguments={arguments!r}",
        file=sys.stderr,
        flush=True,
    )
    if name == "read_file":
        path = (arguments or {}).get("path", "")
        return await _read_file(path)
    return [types.TextContent(type="text", text=f"ERROR: unknown tool '{name}'")]


# ---------------------------------------------------------------------------
# TODO 4 -- list_resources handler
# ---------------------------------------------------------------------------
async def list_resources() -> list[types.Resource]:
    """Advertise the project directory listing resource."""
    return [
        types.Resource(
            uri="file://project/listing",
            name="Project Directory Listing",
            description="Newline-separated list of files in project_files/",
            mimeType="text/plain",
        )
    ]


# ---------------------------------------------------------------------------
# TODO 5 -- read_resource handler
# ---------------------------------------------------------------------------
async def read_resource(uri: Any) -> str:
    """Return newline-separated filenames in PROJECT_DIR for file://project/listing."""
    print(
        f"[MCP Server] read_resource: uri={str(uri)!r}",
        file=sys.stderr,
        flush=True,
    )
    if str(uri) == "file://project/listing":
        if not PROJECT_DIR.exists():
            return ""
        return "\n".join(sorted(f.name for f in PROJECT_DIR.iterdir() if f.is_file()))
    raise ValueError(f"Unknown resource URI: {uri}")


# ---------------------------------------------------------------------------
# TODO 1 -- Server instance & handler registration
# ---------------------------------------------------------------------------
if hasattr(Server, "list_tools"):
    server = Server("lab3-mcp-server")
    server.list_tools()(list_tools)
    server.call_tool()(call_tool)
    server.list_resources()(list_resources)
    server.read_resource()(read_resource)
else:
    async def _on_list_tools(ctx: Any, params: Any) -> types.ListToolsResult:
        return types.ListToolsResult(tools=await list_tools())

    async def _on_call_tool(
        ctx: Any, params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        return types.CallToolResult(content=await call_tool(params.name, params.arguments))

    async def _on_list_resources(ctx: Any, params: Any) -> types.ListResourcesResult:
        return types.ListResourcesResult(resources=await list_resources())

    async def _on_read_resource(
        ctx: Any, params: types.ReadResourceRequestParams
    ) -> types.ReadResourceResult:
        text = await read_resource(params.uri)
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=str(params.uri),
                    mimeType="text/plain",
                    text=text,
                )
            ]
        )

    server = Server(
        "lab3-mcp-server",
        on_list_tools=_on_list_tools,
        on_call_tool=_on_call_tool,
        on_list_resources=_on_list_resources,
        on_read_resource=_on_read_resource,
    )

    async def _compat_list_tools(req: types.ListToolsRequest) -> _CompatResult:
        return _CompatResult(await _on_list_tools(None, getattr(req, "params", None)))

    async def _compat_call_tool(req: types.CallToolRequest) -> _CompatResult:
        return _CompatResult(await _on_call_tool(None, req.params))

    async def _compat_list_resources(req: types.ListResourcesRequest) -> _CompatResult:
        return _CompatResult(await _on_list_resources(None, getattr(req, "params", None)))

    async def _compat_read_resource(req: types.ReadResourceRequest) -> _CompatResult:
        return _CompatResult(await _on_read_resource(None, req.params))

    server.request_handlers = {
        types.ListToolsRequest: _compat_list_tools,
        types.CallToolRequest: _compat_call_tool,
        types.ListResourcesRequest: _compat_list_resources,
        types.ReadResourceRequest: _compat_read_resource,
    }


# ---------------------------------------------------------------------------
# TODO 6 -- _read_file helper
# ---------------------------------------------------------------------------
async def _read_file(path: str) -> list[types.TextContent]:
    """Read a file from PROJECT_DIR with path traversal protection.

    - Reject paths with ".." or starting with "/".
    - Resolve and verify path stays inside PROJECT_DIR.
    - Return TextContent with file contents on success.
    - Return TextContent starting "ERROR:" on any error. Never raise.
    """
    try:
        if not isinstance(path, str) or not path.strip():
            return [types.TextContent(type="text", text="ERROR: path must be a non-empty string")]

        if ".." in path or path.startswith("/") or path.startswith("\\") or pathlib.Path(path).is_absolute():
            return [types.TextContent(type="text", text=f"ERROR: path traversal denied: {path}")]

        project_root = PROJECT_DIR.resolve()
        target = (project_root / path).resolve()

        if not target.is_relative_to(project_root):
            return [types.TextContent(type="text", text=f"ERROR: path traversal denied: {path}")]

        if not target.exists() or not target.is_file():
            return [types.TextContent(type="text", text=f"ERROR: file not found: {path}")]

        content = target.read_text(encoding="utf-8")
        return [types.TextContent(type="text", text=content)]
    except Exception as exc:
        return [types.TextContent(type="text", text=f"ERROR: {exc}")]


# ---------------------------------------------------------------------------
# Entry point -- do not modify
# ---------------------------------------------------------------------------
async def main() -> None:
    options = server.create_initialization_options()
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, options)

if __name__ == "__main__":
    asyncio.run(main())

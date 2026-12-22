"""Expose Hydra's scoped tools through the official MCP protocol over stdio."""
from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path


def _make_tool(Tool, *, name: str, description: str, schema: dict):
    fields = getattr(Tool, 'model_fields', {})
    if 'input_schema' in fields:
        return Tool(name=name, description=description, input_schema=schema)
    return Tool(name=name, description=description, inputSchema=schema)


def _make_call_result(CallToolResult, TextContent, *, text: str, structured: object = None, is_error: bool = False):
    fields = getattr(CallToolResult, 'model_fields', {})
    kwargs: dict = {'content': [TextContent(type='text', text=text)]}
    if 'structured_content' in fields and structured is not None:
        kwargs['structured_content'] = structured
    if 'is_error' in fields:
        kwargs['is_error'] = is_error
    else:
        kwargs['isError'] = is_error
    return CallToolResult(**kwargs)


def create_server(root: Path, *, approval_policy: str = 'deny'):
    from mcp.server import Server
    from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool
    from jsonschema import validate
    from hydra.cli.tool_binding import bind_tools
    from hydra.specialists import READ_TOOLS, catalog
    if not root.is_dir() or approval_policy not in {'deny', 'allow'}:
        raise ValueError('MCP server needs an existing root and deny/allow policy')
    tools = bind_tools(root.resolve(), approval_policy=approval_policy, include_mcp=False)
    # The readonly server does not expose browser actions or broad shell access.
    registry = {t.name: t for t in tools if approval_policy == 'allow' or t.name in READ_TOOLS}

    def _build_tools():
        rows = [_make_tool(Tool, name=t.name, description=t.description, schema=t.parameters) for t in registry.values()]
        rows.append(_make_tool(Tool, name='hydra_specialists', description='List available public specialist profiles.', schema={'type': 'object', 'properties': {}, 'additionalProperties': False}))
        return rows

    async def _invoke_tool(name: str, arguments: dict | None):
        try:
            args = arguments or {}
            if name == 'hydra_specialists':
                validate(args, {'type': 'object', 'properties': {}, 'additionalProperties': False})
                result = {'specialists': catalog()}
            else:
                tool = registry.get(name)
                if tool is None:
                    raise ValueError('unknown or unavailable tool')
                validate(args, tool.parameters)
                result = await asyncio.to_thread(tool.invoke, **args)
            encoded = json.dumps(result, ensure_ascii=False)
            if len(encoded.encode('utf-8')) > 1024 * 1024:
                raise ValueError('tool result exceeded 1 MiB')
            from hydra.tool_outcome import failed
            return _make_call_result(CallToolResult, TextContent, text=encoded, structured=result, is_error=failed(result))
        except Exception as exc:
            return _make_call_result(CallToolResult, TextContent, text=f'Hydra tool failed: {type(exc).__name__}', is_error=True)

    async def listing(ctx, params):
        return ListToolsResult(tools=_build_tools())

    async def calling(ctx, params):
        return await _invoke_tool(params.name, params.arguments)

    init_params = inspect.signature(Server.__init__).parameters
    if 'version' in init_params and 'on_list_tools' in init_params and 'on_call_tool' in init_params:
        return Server('Hydra', version='1.0.0', on_list_tools=listing, on_call_tool=calling)

    # Compatibility path for mcp<2.3 where Server(name) registers handlers via request_handlers.
    from mcp.types import CallToolRequest, ListToolsRequest, ServerResult
    server = Server('Hydra')

    async def legacy_listing(_req):
        return ServerResult(ListToolsResult(tools=_build_tools()))

    async def legacy_calling(req):
        return ServerResult(await _invoke_tool(req.params.name, req.params.arguments))

    server.request_handlers[ListToolsRequest] = legacy_listing
    server.request_handlers[CallToolRequest] = legacy_calling
    return server


def serve(root: Path, *, approval_policy: str = 'deny') -> None:
    from mcp.server.stdio import stdio_server
    server = create_server(root, approval_policy=approval_policy)
    async def run():
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())
    asyncio.run(run())

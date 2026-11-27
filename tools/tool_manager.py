from agent.data_types import ToolCall, ToolResult
from tools.tool import Tool


class ToolManager:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        for schema in tool.get_schemas():
            self._tools[schema["function"]["name"]] = tool

    def get_schemas(self) -> list[dict]:
        schemas = {}
        for tool in dict.fromkeys(self._tools.values()):
            for schema in tool.get_schemas():
                name = schema["function"]["name"]
                if self._tools.get(name) is tool:
                    schemas[name] = schema
        return list(schemas.values())

    def execute(self, call: ToolCall) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:
            return ToolResult(call.id, False, f"Unknown tool: {call.name}")
        return tool.execute(call)

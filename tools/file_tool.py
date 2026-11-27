import json
from pathlib import Path
from typing import cast

from agent.data_types import ToolCall, ToolResult
from tools.security_manager import SecurityManager
from tools.tool import Tool


class FileTool(Tool):
    def __init__(self, security: SecurityManager) -> None:
        schemas = []
        for name, description, arguments in (
            ("list_files", "List the direct children of a project directory.", ["path"]),
            ("read_file", "Read a UTF-8 project file.", ["path"]),
            ("write_file", "Create or overwrite a UTF-8 project file.", ["path", "content"]),
        ):
            schemas.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": {key: {"type": "string"} for key in arguments},
                        "required": arguments,
                        "additionalProperties": False,
                    },
                },
            })
        super().__init__(security, schemas)

    def _perform(self, call: ToolCall) -> ToolResult:
        arguments = call.arguments
        required = {"path", "content"} if call.name == "write_file" else {"path"}
        if arguments.keys() != required:
            return ToolResult(call.id, False, f"Expected arguments: {', '.join(sorted(required))}")

        try:
            # check() has validated path; both steps resolve from the fixed working directory.
            path = Path(cast(str, arguments["path"])).resolve()
            if call.name == "list_files":
                names = [child.name for child in self.__list_files(path)]
                return ToolResult(call.id, True, json.dumps(names, ensure_ascii=False))
            if call.name == "read_file":
                return ToolResult(call.id, True, self.__read_file(path))
            if call.name == "write_file":
                content = arguments["content"]
                if not isinstance(content, str):
                    return ToolResult(call.id, False, "Expected a string for content")
                self.__write_file(path, content)
                return ToolResult(call.id, True, "File written", changedPath=path)
            return ToolResult(call.id, False, f"Unsupported file operation: {call.name}")
        except (OSError, RuntimeError, ValueError) as error:
            return ToolResult(call.id, False, str(error))

    def __list_files(self, path: Path) -> list[Path]:
        return sorted(path.iterdir())

    def __read_file(self, path: Path) -> str:
        with path.open(encoding="utf-8", newline="") as file:
            return file.read()

    def __write_file(self, path: Path, content: str) -> None:
        data = content.encode("utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

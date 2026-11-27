from pathlib import Path

from agent.data_types import PermissionDecision, ToolCall


class SecurityManager:
    def __init__(self) -> None:
        self._allowedRoot: Path = Path.cwd().resolve()
        self._allowedCommands: list[list[str]] = [
            ["git", "status", "--short"],
            ["git", "diff"],
            ["git", "diff", "--stat"],
            ["git", "diff", "--cached"],
            ["git", "log", "-5", "--oneline"],
        ]

    def check(self, call: ToolCall) -> PermissionDecision:
        if call.name == "run_command":
            if not isinstance(call.arguments, dict) or call.arguments.keys() != {"command"}:
                return PermissionDecision(False, "Expected only the command argument")
            command = call.arguments["command"]
            # Exact list equality also enforces the string-array schema for JSON inputs.
            if command not in self._allowedCommands:
                return PermissionDecision(False, "Expected an allowlisted Git argument array")
            return PermissionDecision(True, "Git command is allowed")

        if call.name not in ("list_files", "read_file", "write_file"):
            return PermissionDecision(False, f"Unsupported operation: {call.name}")

        path = call.arguments.get("path")
        if not isinstance(path, str) or not path:
            return PermissionDecision(False, "Expected a non-empty string for path")
        try:
            target = Path(path).resolve()
        except (OSError, RuntimeError, ValueError) as error:
            return PermissionDecision(False, f"Invalid path: {error}")

        if not target.is_relative_to(self._allowedRoot):
            return PermissionDecision(False, "Path is outside the project root")
        return PermissionDecision(True, "Path is within the project root")

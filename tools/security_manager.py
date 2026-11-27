import re
from pathlib import Path

from agent.data_types import PermissionDecision, ToolCall


GITHUB_REPO_URL = re.compile(
    r"https://github\.com/[A-Za-z0-9][A-Za-z0-9-]*/(?!\.{1,2}/?$)[A-Za-z0-9_.-]+/?"
)


class SecurityManager:
    def __init__(self) -> None:
        self._allowedRoot: Path = Path.cwd().resolve()
        self._allowedCommands: list[list[str]] = [
            ["git", "status", "--short"],
            ["git", "diff"],
            ["git", "diff", "--stat"],
            ["git", "diff", "--cached"],
            ["git", "log", "-5", "--oneline"],
            ["git", "init"],
            ["git", "push", "-u", "origin", "main"],
        ]

    def check(self, call: ToolCall) -> PermissionDecision:
        if call.name == "run_command":
            if not isinstance(call.arguments, dict) or call.arguments.keys() != {"command"}:
                return PermissionDecision(False, "Expected only the command argument")
            command = call.arguments["command"]
            if not isinstance(command, list) or not all(
                isinstance(item, str) and item and "\x00" not in item for item in command
            ):
                return PermissionDecision(False, "Expected a Git argument array")
            if command in self._allowedCommands:
                return PermissionDecision(True, "Git command is allowed")
            match command:
                case ["git", "commit", "-m", message] if message.strip():
                    return PermissionDecision(True, "Commit message supplied")
                case ["git", "remote", "add", "origin", url] if GITHUB_REPO_URL.fullmatch(url):
                    return PermissionDecision(True, "GitHub repository URL supplied")
                case ["git", "add", *files] if files:
                    try:
                        for name in files:
                            path = Path(name)
                            if name.startswith(("-", ":")) or any(c in name for c in "*?[]"):
                                return PermissionDecision(False, "Specify individual file paths")
                            target = (self._allowedRoot / path).resolve()
                            relative = target.relative_to(self._allowedRoot)
                            if not target.is_file() or path.is_symlink():
                                return PermissionDecision(False, "Specify a regular project file")
                            parts = [p.lower().split(":")[0].rstrip(" .") for p in relative.parts]
                            if ".git" in parts or any(p == ".env" or p.startswith(".env.") for p in parts):
                                return PermissionDecision(False, "Cannot stage this file")
                    except (OSError, ValueError, RuntimeError):
                        return PermissionDecision(False, "Invalid project file path")
                    return PermissionDecision(True, "Explicit project files supplied")
            return PermissionDecision(False, "Git command is not allowed")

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
        if any(part.lower().split(":")[0].rstrip(" .") == ".git"
               for part in (*Path(path).parts, *target.parts)):
            return PermissionDecision(False, "Direct access to Git metadata is denied")
        return PermissionDecision(True, "Path is within the project root")

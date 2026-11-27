import os
import subprocess
from pathlib import Path
from typing import cast

from agent.data_types import ToolCall, ToolResult
from tools.security_manager import SecurityManager
from tools.tool import Tool


class CommandTool(Tool):
    def __init__(self, security: SecurityManager, workingDirectory: Path, timeout: int) -> None:
        self._workingDirectory = workingDirectory.resolve()
        self._timeout = timeout
        schema = {
            "type": "function",
            "function": {
                "name": "run_command",
                "description": (
                    "Inspect the project repository. Supported commands: git status --short, "
                    "git diff, git diff --stat, git diff --cached, git log -5 --oneline. "
                    "Supply each word as a separate array item."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"command": {"type": "array", "items": {"type": "string"}}},
                    "required": ["command"],
                    "additionalProperties": False,
                },
            },
        }
        super().__init__(security, [schema])

    def _perform(self, call: ToolCall) -> ToolResult:
        root = self._workingDirectory
        git_dir = root / ".git"
        env = {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_NO_LAZY_FETCH": "1",
        }
        if os.name == "nt":
            git = Path("C:/Program Files/Git/mingw64/bin/git.exe")
            if "SystemRoot" in os.environ:
                env["SystemRoot"] = os.environ["SystemRoot"]
        else:
            git = Path("/usr/bin/git")

        try:
            if not git_dir.is_dir() or git_dir.resolve() != git_dir:
                return ToolResult(call.id, False, "Expected a local .git directory at the project root")
            if os.path.lexists(git_dir / "commondir"):
                return ToolResult(call.id, False, "Linked Git worktrees are unsupported")
            git = git.resolve()
            if not git.is_file() or git.is_relative_to(root):
                return ToolResult(call.id, False, "Git is unavailable at the trusted installation path")

            _, subcommand, *options = cast(list[str], call.arguments["command"])
            if subcommand in ("diff", "log"):
                options.extend(["--no-ext-diff", "--no-textconv"])
            if subcommand == "log":
                options.append("--no-show-signature")
            argv = [
                str(git), "--no-pager", "--no-optional-locks",
                f"--git-dir={git_dir}", f"--work-tree={root}",
                "-c", "core.fsmonitor=false",
                "-c", "diff.autoRefreshIndex=false",
                subcommand, *options,
            ]
            result = subprocess.run(
                argv,
                cwd=root,
                env=env,
                shell=False,
                timeout=self._timeout,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return ToolResult(call.id, False, f"Git timed out after {self._timeout} seconds")
        except (OSError, RuntimeError) as error:
            return ToolResult(call.id, False, str(error))

        if result.returncode != 0:
            return ToolResult(call.id, False, f"Git exited with code {result.returncode}\n{result.stdout}")
        return ToolResult(call.id, True, result.stdout)

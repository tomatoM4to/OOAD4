import os
import re
import subprocess
from pathlib import Path
from typing import cast

from agent.data_types import ToolCall, ToolResult
from tools.security_manager import GITHUB_REPO_URL, SecurityManager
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
                    "Supported commands: git status --short, "
                    "git diff, git diff --stat, git diff --cached, git log -5 --oneline. "
                    "Also: git init, git add <file>..., git commit -m <message>, "
                    "git remote add origin <HTTPS GitHub URL>, git push -u origin main. "
                    "Supply each argument as a separate array item."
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
        _, subcommand, *options = cast(list[str], call.arguments["command"])
        env = {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_ALLOW_PROTOCOL": "https",
            "GCM_INTERACTIVE": "never",
        }
        if os.name == "nt":
            git = Path("C:/Program Files/Git/mingw64/bin/git.exe")
            if "SystemRoot" in os.environ:
                env["SystemRoot"] = os.environ["SystemRoot"]
        else:
            git = Path("/usr/bin/git")

        if subcommand in ("commit", "push"):
            # Read the configured identity and HTTPS credential helper. Never copy
            # the whole parent environment, which includes the model API key.
            del env["GIT_CONFIG_GLOBAL"], env["GIT_CONFIG_NOSYSTEM"]
            for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
                if key in os.environ:
                    env[key] = os.environ[key]
            search_dirs = [str(git.parent)]
            if os.name == "nt":
                search_dirs.append(str(git.parents[2] / "usr" / "bin"))
                if "SystemRoot" in env:
                    search_dirs.append(str(Path(env["SystemRoot"]) / "System32"))
            else:
                search_dirs.extend(os.defpath.split(os.pathsep))
            env["PATH"] = os.pathsep.join(search_dirs)

        def run_git(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [
                    str(git), "--no-pager", "--no-optional-locks", "--literal-pathspecs",
                    f"--git-dir={git_dir}", f"--work-tree={root}",
                    "-c", "core.fsmonitor=false", "-c", "diff.autoRefreshIndex=false",
                    "-c", "core.hooksPath=/dev/null", "-c", "maintenance.auto=false",
                    "-c", "gc.auto=0", "-c", "user.useConfigOnly=true",
                    "-c", "remote.origin.mirror=false", "-c", "http.followRedirects=false",
                    *args,
                ],
                cwd=root, env=env, shell=False, timeout=self._timeout,
                stdin=subprocess.DEVNULL, capture_output=True,
                encoding="utf-8", errors="replace",
            )

        try:
            if subcommand == "init":
                if os.path.lexists(git_dir):
                    return ToolResult(call.id, False, "Git metadata already exists")
                options = ["--initial-branch=main", "--template="]
            elif not git_dir.is_dir() or git_dir.resolve() != git_dir:
                return ToolResult(call.id, False, "Expected a local .git directory at the project root")
            if os.path.lexists(git_dir / "commondir"):
                return ToolResult(call.id, False, "Linked Git worktrees are unsupported")
            git = git.resolve()
            if not git.is_file() or git.is_relative_to(root):
                return ToolResult(call.id, False, "Git is unavailable at the trusted installation path")

            if subcommand in ("diff", "log"):
                options.extend(["--no-ext-diff", "--no-textconv"])
            if subcommand == "log":
                options.append("--no-show-signature")
            if subcommand == "add":
                files = [(root / name).resolve().relative_to(root).as_posix() for name in options]
                options = ["--", *files]
            if subcommand == "commit":
                options = ["--no-gpg-sign", *options]

            if subcommand == "remote":
                existing = run_git("config", "--local", "--get-all", "remote.origin.url")
                if existing.returncode == 0:
                    if existing.stdout.splitlines() == [options[-1]]:
                        return ToolResult(call.id, True, "Origin already matches the supplied URL")
                    return ToolResult(call.id, False, "Existing origin differs from the supplied URL")

            if subcommand == "push":
                branch = run_git("symbolic-ref", "--quiet", "HEAD")
                configured = run_git("config", "--get-all", "remote.origin.url")
                effective = run_git("remote", "get-url", "--push", "--all", "origin")
                url = configured.stdout.rstrip("\n")
                if (branch.returncode or branch.stdout.rstrip("\n") != "refs/heads/main"
                        or configured.returncode or effective.returncode or not GITHUB_REPO_URL.fullmatch(url)
                        or effective.stdout.splitlines() != [url]):
                    return ToolResult(call.id, False, "Push requires main and one matching HTTPS GitHub origin")
                options = ["-u", "--no-follow-tags", "--no-signed", "--recurse-submodules=no",
                           "origin", "refs/heads/main:refs/heads/main"]

            result = run_git(subcommand, *options)
        except subprocess.TimeoutExpired:
            return ToolResult(call.id, False, f"Git timed out after {self._timeout} seconds")
        except (OSError, RuntimeError, ValueError) as error:
            return ToolResult(call.id, False, str(error))

        if subcommand == "push":
            # Transport and credential helper diagnostics may contain credentials.
            if result.returncode:
                return ToolResult(call.id, False, f"Push failed (exit {result.returncode}). Check authentication, access and remote history.")
            return ToolResult(call.id, True, f"Pushed main to {url}")
        output = result.stdout + result.stderr
        output = re.sub(r"https://[^/\s]+@github\.com", "https://github.com", output, flags=re.I)
        output = re.sub(r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]+", "[redacted]", output)
        if result.returncode != 0:
            return ToolResult(call.id, False, f"Git exited with code {result.returncode}\n{output}")
        return ToolResult(call.id, True, output)

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path


class TaskStatus(Enum):
    IDLE = auto()
    RUNNING = auto()
    COMPLETED = auto()
    ITERATION_LIMIT = auto()
    STOPPED = auto()
    ERROR = auto()


class EventType(Enum):
    TASK_STARTED = auto()
    LLM_REQUEST = auto()
    TOOL_STARTED = auto()
    TOOL_RESULT = auto()
    TASK_COMPLETED = auto()
    TASK_STOPPED = auto()
    TASK_ERROR = auto()


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, object]


@dataclass
class Message:
    role: str
    content: str | None = None
    toolCalls: list[ToolCall] = field(default_factory=list)
    toolCallId: str | None = None


@dataclass
class LLMResponse:
    message: Message
    finishReason: str


@dataclass
class ToolResult:
    callId: str
    success: bool
    output: str
    changedPath: Path | None = None


@dataclass
class TaskResult:
    status: TaskStatus
    summary: str
    changedFiles: list[Path]


@dataclass
class PermissionDecision:
    allowed: bool
    reason: str

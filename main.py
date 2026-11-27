import os
from pathlib import Path

from agent.core.agent_executor import AgentExecutor
from agent.core.llm_client import LLMClient
from agent.core.project_context import ProjectContext
from tools.file_tool import FileTool
from tools.security_manager import SecurityManager
from tools.tool_manager import ToolManager
from ui.output_adapters.chat_interface import ChatInterface


def main() -> None:
    model = os.environ.get("NVIDIA_MODEL", "").strip()
    if not model:
        raise SystemExit("NVIDIA_MODEL 환경 변수에 모델 ID를 설정하세요.")
    if not os.environ.get("NVIDIA_API_KEY"):
        raise SystemExit("NVIDIA_API_KEY 환경 변수를 설정하세요.")

    context = ProjectContext(
        Path.cwd().resolve(),
        "Use the available file tools to carry out the user's project request. "
        "Summarize the work performed and any remaining limitations.",
    )
    llm = LLMClient(modelName=model, timeout=60)
    security = SecurityManager()
    tool_manager = ToolManager()
    tool_manager.register(FileTool(security))
    agent = AgentExecutor(context, llm, tool_manager, maxIterations=10)
    ChatInterface(agent).run()


if __name__ == "__main__":
    main()

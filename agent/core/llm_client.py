import json
import os
from typing import cast

from openai import OpenAI, omit
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam

from agent.data_types import LLMResponse, Message, ToolCall


class LLMClient:
    def __init__(self, modelName: str, timeout: int) -> None:
        self._modelName = modelName
        self._timeout = timeout

    def chat(self, messages: list[Message], tools: list[dict]) -> LLMResponse:
        payload = []
        for message in messages:
            entry: dict[str, object] = {"role": message.role, "content": message.content}
            if message.toolCalls:
                entry["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.arguments, ensure_ascii=False),
                        },
                    }
                    for call in message.toolCalls
                ]
            if message.toolCallId is not None:
                entry["tool_call_id"] = message.toolCallId
            payload.append(cast(ChatCompletionMessageParam, entry))

        with OpenAI(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=os.environ["NVIDIA_API_KEY"],
            timeout=self._timeout,
            max_retries=0,
        ) as client:
            completion = client.chat.completions.create(
                model=self._modelName,
                messages=payload,
                tools=cast(list[ChatCompletionToolParam], tools) if tools else omit,
                stream=False,
            )

        if not completion.choices:
            raise ValueError("Missing completion choice")
        choice = completion.choices[0]
        message = choice.message
        calls = []
        for item in message.tool_calls or []:
            if item.type != "function":
                raise ValueError("Unsupported tool call type")
            arguments = json.loads(item.function.arguments)
            if not isinstance(arguments, dict):
                raise ValueError("Expected a JSON object for tool arguments")
            calls.append(ToolCall(item.id, item.function.name, arguments))
        return LLMResponse(Message(message.role, message.content, calls), choice.finish_reason)

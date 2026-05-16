import json
import re
from typing import Any, Dict, List, Optional

from litellm.constants import STREAM_SSE_DONE_STRING
from litellm.exceptions import AuthenticationError
from litellm.litellm_core_utils.core_helpers import process_response_headers
from litellm.litellm_core_utils.llm_response_utils.convert_dict_to_response import (
    _safe_convert_created_field,
)
from litellm.llms.openai.common_utils import OpenAIError
from litellm.llms.openai.responses.transformation import OpenAIResponsesAPIConfig
from litellm.types.llms.openai import (
    ResponsesAPIResponse,
    ResponsesAPIStreamEvents,
)
from litellm.types.router import GenericLiteLLMParams
from litellm.types.utils import LlmProviders
from litellm.utils import CustomStreamWrapper

from ..authenticator import Authenticator
from ..common_utils import (
    CHATGPT_API_BASE,
    GetAccessTokenError,
    ensure_chatgpt_session_id,
    get_chatgpt_auth_file,
    get_chatgpt_default_headers,
    get_chatgpt_default_instructions,
)

CHATGPT_RESPONSE_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
CHATGPT_RESPONSE_NAME_INVALID_CHARS_RE = re.compile(r"[^a-zA-Z0-9_-]+")


class ChatGPTResponsesAPIConfig(OpenAIResponsesAPIConfig):
    def __init__(self) -> None:
        super().__init__()
        self.authenticator = Authenticator()

    @property
    def custom_llm_provider(self) -> LlmProviders:
        return LlmProviders.CHATGPT

    def validate_environment(
        self,
        headers: dict,
        model: str,
        litellm_params: Optional[GenericLiteLLMParams],
    ) -> dict:
        auth_file = get_chatgpt_auth_file(litellm_params)
        try:
            access_token = self.authenticator.get_access_token(auth_file=auth_file)
        except GetAccessTokenError as e:
            raise AuthenticationError(
                model=model,
                llm_provider="chatgpt",
                message=str(e),
            )

        account_id = self.authenticator.get_account_id(auth_file=auth_file)
        session_id = ensure_chatgpt_session_id(litellm_params)
        default_headers = get_chatgpt_default_headers(
            access_token, account_id, session_id
        )
        return {**default_headers, **headers}

    def transform_responses_api_request(
        self,
        model: str,
        input: Any,
        response_api_optional_request_params: dict,
        litellm_params: GenericLiteLLMParams,
        headers: dict,
    ) -> dict:
        input = self.normalize_chatgpt_input(input)
        input = self.sanitize_chatgpt_response_names(input)
        request = super().transform_responses_api_request(
            model,
            input,
            response_api_optional_request_params,
            litellm_params,
            headers,
        )
        request["input"] = self.sanitize_chatgpt_response_names(request.get("input"))
        base_instructions = get_chatgpt_default_instructions()
        existing_instructions = request.get("instructions")
        if existing_instructions:
            if base_instructions not in existing_instructions:
                request["instructions"] = (
                    f"{base_instructions}\n\n{existing_instructions}"
                )
        else:
            request["instructions"] = base_instructions
        request["store"] = False
        request["stream"] = True
        include = list(request.get("include") or [])
        if "reasoning.encrypted_content" not in include:
            include.append("reasoning.encrypted_content")
        request["include"] = include

        allowed_keys = {
            "model",
            "input",
            "instructions",
            "stream",
            "store",
            "include",
            "tools",
            "tool_choice",
            "reasoning",
            "previous_response_id",
            "truncation",
        }

        return {k: v for k, v in request.items() if k in allowed_keys}

    @staticmethod
    def normalize_chatgpt_input(
        input_value: Any,
    ) -> Any:
        """ChatGPT Codex expects Responses API input as a list of input items."""
        if isinstance(input_value, str):
            return [
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": input_value}],
                }
            ]
        return input_value

    @staticmethod
    def sanitize_chatgpt_response_name(name: str) -> str:
        if CHATGPT_RESPONSE_NAME_RE.match(name):
            return name
        sanitized = CHATGPT_RESPONSE_NAME_INVALID_CHARS_RE.sub("_", name).strip("_")
        return sanitized or "item"

    @classmethod
    def sanitize_chatgpt_response_names(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [cls.sanitize_chatgpt_response_names(item) for item in value]
        if isinstance(value, dict):
            sanitized: Dict[str, Any] = {}
            for key, item in value.items():
                if key == "name" and isinstance(item, str):
                    sanitized[key] = cls.sanitize_chatgpt_response_name(item)
                else:
                    sanitized[key] = cls.sanitize_chatgpt_response_names(item)
            return sanitized
        return value

    def transform_response_api_response(
        self,
        model: str,
        raw_response: Any,
        logging_obj: Any,
    ):
        content_type = (raw_response.headers or {}).get("content-type", "")
        body_text = raw_response.text or ""
        if "text/event-stream" not in content_type.lower():
            trimmed_body = body_text.lstrip()
            if not (
                trimmed_body.startswith("event:")
                or trimmed_body.startswith("data:")
                or "\nevent:" in body_text
                or "\ndata:" in body_text
            ):
                return super().transform_response_api_response(
                    model=model,
                    raw_response=raw_response,
                    logging_obj=logging_obj,
                )

        logging_obj.post_call(
            original_response=raw_response.text,
            additional_args={"complete_input_dict": {}},
        )

        completed_response = None
        error_message = None
        output_items_by_index: Dict[int, Any] = {}
        output_text_by_index: Dict[int, str] = {}
        for chunk in body_text.splitlines():
            stripped_chunk = CustomStreamWrapper._strip_sse_data_from_chunk(chunk)
            if not stripped_chunk:
                continue
            stripped_chunk = stripped_chunk.strip()
            if not stripped_chunk:
                continue
            if stripped_chunk == STREAM_SSE_DONE_STRING:
                break
            try:
                parsed_chunk = json.loads(stripped_chunk)
            except json.JSONDecodeError:
                continue
            if not isinstance(parsed_chunk, dict):
                continue
            event_type = parsed_chunk.get("type")
            if event_type == ResponsesAPIStreamEvents.OUTPUT_ITEM_DONE:
                item = parsed_chunk.get("item")
                output_index = parsed_chunk.get("output_index", 0)
                if isinstance(item, dict):
                    output_items_by_index[int(output_index or 0)] = item
                continue
            if event_type == ResponsesAPIStreamEvents.OUTPUT_TEXT_DONE:
                output_index = parsed_chunk.get("output_index", 0)
                text = parsed_chunk.get("text")
                if isinstance(text, str):
                    output_text_by_index[int(output_index or 0)] = text
                continue
            if event_type == ResponsesAPIStreamEvents.RESPONSE_COMPLETED:
                response_payload = parsed_chunk.get("response")
                if isinstance(response_payload, dict):
                    response_payload = dict(response_payload)
                    if "created_at" in response_payload:
                        response_payload["created_at"] = _safe_convert_created_field(
                            response_payload["created_at"]
                        )
                    if not response_payload.get("output"):
                        output_items: List[Any] = [
                            output_items_by_index[index]
                            for index in sorted(output_items_by_index)
                        ]
                        if not output_items and output_text_by_index:
                            output_items = [
                                {
                                    "type": "message",
                                    "role": "assistant",
                                    "content": [
                                        {
                                            "type": "output_text",
                                            "text": output_text_by_index[index],
                                            "annotations": [],
                                        }
                                    ],
                                }
                                for index in sorted(output_text_by_index)
                            ]
                        if output_items:
                            response_payload["output"] = output_items
                    try:
                        completed_response = ResponsesAPIResponse(**response_payload)
                    except Exception:
                        completed_response = ResponsesAPIResponse.model_construct(
                            **response_payload
                        )
                break
            if event_type in (
                ResponsesAPIStreamEvents.RESPONSE_FAILED,
                ResponsesAPIStreamEvents.ERROR,
            ):
                error_obj = parsed_chunk.get("error") or (
                    parsed_chunk.get("response") or {}
                ).get("error")
                if error_obj is not None:
                    if isinstance(error_obj, dict):
                        error_message = error_obj.get("message") or str(error_obj)
                    else:
                        error_message = str(error_obj)

        if completed_response is None:
            raise OpenAIError(
                message=error_message or raw_response.text,
                status_code=raw_response.status_code,
            )

        raw_headers = dict(raw_response.headers)
        processed_headers = process_response_headers(raw_headers)
        if not hasattr(completed_response, "_hidden_params"):
            setattr(completed_response, "_hidden_params", {})
        completed_response._hidden_params["additional_headers"] = processed_headers
        completed_response._hidden_params["headers"] = raw_headers
        return completed_response

    def get_complete_url(
        self,
        api_base: Optional[str],
        litellm_params: dict,
    ) -> str:
        api_base = api_base or self.authenticator.get_api_base() or CHATGPT_API_BASE
        api_base = api_base.rstrip("/")
        return f"{api_base}/responses"

    def supports_native_websocket(self) -> bool:
        """ChatGPT does not support native WebSocket for Responses API"""
        return False

    def should_fake_stream(
        self,
        model: Optional[str],
        stream: Optional[bool],
        custom_llm_provider: Optional[str] = None,
    ) -> bool:
        """ChatGPT Codex requires stream=true in the provider request body."""
        return False

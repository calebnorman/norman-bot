"""Bedrock LLM wrapper for NormanOS."""

import json
import logging
from typing import Any

import boto3
from pydantic import BaseModel

logger = logging.getLogger(__name__)

MODEL_ID = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"


class BedrockLLM(BaseModel):
    """Wrapper around AWS Bedrock Runtime for Claude invocations."""

    region_name: str = "us-east-1"
    model_id: str = MODEL_ID

    model_config = {"arbitrary_types_allowed": True}

    def _get_client(self) -> Any:
        """Create a Bedrock Runtime client."""
        return boto3.client("bedrock-runtime", region_name=self.region_name)

    def invoke(self, messages: list[dict], system_prompt: str = "") -> str:
        """Invoke Claude via Bedrock and return the response text.

        Args:
            messages: List of message dicts with 'role' and 'content' keys.
            system_prompt: Optional system prompt string.

        Returns:
            The assistant's response text.
        """
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 4096,
            "messages": messages,
        }
        if system_prompt:
            body["system"] = system_prompt

        try:
            client = self._get_client()
            response = client.invoke_model(
                modelId=self.model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(body),
            )
            result = json.loads(response["body"].read())
            return result["content"][0]["text"]
        except Exception as e:
            logger.error("Bedrock invocation failed: %s", e)
            raise

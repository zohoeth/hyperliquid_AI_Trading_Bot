"""DeepSeek API client - placeholder for future implementation."""

from typing import Any
from src.config import settings


class DeepSeekClient:
    """
    DeepSeek LLM client.

    This is a placeholder. Implementation will be added after reviewing
    the DeepSeek API documentation, especially for the Reasoner model.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
    ):
        """Initialize DeepSeek client."""
        self.api_key = api_key or settings.deepseek_api_key
        self.model = model or settings.deepseek_model
        self.reasoner_model = settings.deepseek_reasoner_model

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """
        Get chat completion from DeepSeek.

        Standard chat model for general agent tasks.
        """
        raise NotImplementedError("To be implemented with DeepSeek API")

    async def reasoner_completion(
        self,
        prompt: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Get completion from DeepSeek Reasoner model.

        Reasoner model has different structure/parameters.
        To be implemented based on official documentation.
        """
        raise NotImplementedError("To be implemented with DeepSeek Reasoner API")

    async def stream_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
    ) -> Any:
        """Stream chat completion."""
        raise NotImplementedError("To be implemented with DeepSeek API")


class DeepSeekReasonerClient:
    """
    Specialized client for DeepSeek Reasoner model.

    Reasoner model may have different API structure, parameters,
    and response format compared to standard chat model.

    Implementation pending official documentation review.
    """

    def __init__(self, api_key: str | None = None):
        """Initialize DeepSeek Reasoner client."""
        self.api_key = api_key or settings.deepseek_api_key
        self.model = settings.deepseek_reasoner_model

    async def reason(
        self,
        problem: str,
        context: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Use Reasoner model to analyze and reason about a problem.

        The Reasoner model is designed for complex reasoning tasks.
        Implementation will be based on official API documentation.
        """
        raise NotImplementedError("To be implemented with DeepSeek Reasoner API")

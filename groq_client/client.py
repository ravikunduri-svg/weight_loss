import asyncio

from openai import AsyncOpenAI

from config import Config

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=Config.GROQ_API_KEY,
            base_url=Config.GROQ_BASE_URL,
        )
    return _client


async def call_groq(system: str, user_content: str, retries: int = 2) -> str:
    """
    Call the Groq API with exponential backoff retries.

    Args:
        system: System prompt string.
        user_content: User message string.
        retries: Number of retry attempts after first failure (default 2).

    Returns:
        Stripped string content from the model response.

    Raises:
        Exception: Re-raises the last exception after all retries are exhausted.
    """
    client = _get_client()
    for attempt in range(retries + 1):
        try:
            response = await client.chat.completions.create(
                model=Config.GROQ_MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.4,
            )
            return response.choices[0].message.content.strip()
        except Exception:
            if attempt == retries:
                raise
            await asyncio.sleep(2 ** attempt)

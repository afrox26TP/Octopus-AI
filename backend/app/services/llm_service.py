from typing import Any

import httpx

from app.settings import settings


SYSTEM_PROMPT = (
    "You are a concise sales AI assistant. "
    "Help generate natural, professional conversation in Czech or English."
)


async def generate_chat_reply(
    message: str,
    history: list[dict[str, Any]] | None = None,
    system_prompt: str | None = None,
) -> str:
    history = history or []
    prompt = system_prompt or SYSTEM_PROMPT
    messages = [{"role": "system", "content": prompt}, *history, {"role": "user", "content": message}]

    payload = {
        "model": settings.ollama_model,
        "messages": messages,
        "stream": False,
    }

    url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "No answer from model.")
    except Exception as exc:
        # Graceful fallback so frontend can still be tested without local LLM.
        return (
            "[LLM fallback] Nepodarilo se spojit s Ollama serverem. "
            f"Zprava: {exc}."
        )

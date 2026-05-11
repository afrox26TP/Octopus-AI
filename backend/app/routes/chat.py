from fastapi import APIRouter

from app.schemas import ChatRequest, ChatResponse
from app.services.llm_service import generate_chat_reply
from app.settings import settings

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    history = [message.model_dump() for message in request.history]
    answer = await generate_chat_reply(request.message, history)
    return ChatResponse(answer=answer, model=settings.ollama_model)

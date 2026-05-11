from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = []


class ChatResponse(BaseModel):
    answer: str
    model: str


class ColdCallLead(BaseModel):
    name: str
    phone: str
    company: str | None = None
    context: str | None = None


class ColdCallRequest(BaseModel):
    lead: ColdCallLead
    campaign_goal: str = "Book a sales meeting"


class ColdCallResponse(BaseModel):
    status: str
    session_id: str
    detail: str
    call_sid: str | None = None

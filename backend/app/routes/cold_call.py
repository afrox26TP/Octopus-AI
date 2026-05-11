from fastapi import APIRouter, Form, Response

from app.schemas import ColdCallRequest, ColdCallResponse
from app.services.vocode_service import (
    get_call_reply_twiml,
    get_call_start_twiml,
    start_cold_call,
    update_call_status,
)

router = APIRouter(prefix="/api/cold-call", tags=["cold-call"])


@router.post("/start", response_model=ColdCallResponse)
async def create_call(request: ColdCallRequest) -> ColdCallResponse:
    status, session_id, detail, call_sid = await start_cold_call(request)
    return ColdCallResponse(status=status, session_id=session_id, detail=detail, call_sid=call_sid)


@router.post("/twiml/{session_id}")
async def cold_call_twiml(session_id: str) -> Response:
    return Response(content=get_call_start_twiml(session_id), media_type="application/xml")


@router.post("/respond/{session_id}")
async def cold_call_respond(session_id: str, speech_result: str = Form(default="")) -> Response:
    xml = await get_call_reply_twiml(session_id=session_id, speech_result=speech_result)
    return Response(content=xml, media_type="application/xml")


@router.post("/status/{session_id}")
async def cold_call_status(
    session_id: str,
    call_status: str = Form(default=""),
    call_sid: str = Form(default=""),
) -> dict[str, str]:
    update_call_status(session_id=session_id, call_status=call_status, call_sid=call_sid)
    return {"ok": "true"}

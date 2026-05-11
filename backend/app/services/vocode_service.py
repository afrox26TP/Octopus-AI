import uuid
import contextlib
from typing import Any
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import asyncio
import httpx

from app.schemas import ColdCallRequest
from app.services.llm_service import generate_chat_reply
from app.settings import settings

_CALL_SESSIONS: dict[str, dict[str, Any]] = {}


def _normalize_base_url(url: str) -> str:
    return url.rstrip("/")


def _build_twiml_say_and_listen(text: str, action_url: str) -> str:
    safe_text = escape(text)
    safe_action_url = escape(action_url)
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
        "<Response>"
        f"<Say language=\"cs-CZ\">{safe_text}</Say>"
        "<Gather "
        "input=\"speech\" "
        "speechTimeout=\"auto\" "
        "timeout=\"5\" "
        "language=\"cs-CZ\" "
        "method=\"POST\" "
        f"action=\"{safe_action_url}\""
        ">"
        "<Say language=\"cs-CZ\">Jsem ready, posloucham.</Say>"
        "</Gather>"
        f"<Redirect method=\"POST\">{safe_action_url}</Redirect>"
        "</Response>"
    )


def _build_twiml_end(text: str) -> str:
    safe_text = escape(text)
    return (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
        "<Response>"
        f"<Say language=\"cs-CZ\">{safe_text}</Say>"
        "<Hangup/>"
        "</Response>"
    )


def _system_prompt_for_session(session: dict[str, Any]) -> str:
    lead = session["lead"]
    return (
        "You are a Czech-speaking AI cold caller. Keep responses short, spoken, and natural. "
        "Goal is to book a short meeting. Do not use bullet points. "
        "If the user clearly refuses, politely close the call in 1 sentence. "
        f"Lead name: {lead.get('name', '')}. "
        f"Company: {lead.get('company', '')}. "
        f"Campaign goal: {session.get('campaign_goal', '')}. "
        f"Context: {lead.get('context', '')}."
    )


def _response_url(base_url: str, session_id: str) -> str:
    return f"{base_url}/api/cold-call/respond/{session_id}"


def _normalized_provider() -> str:
    # Backward compatibility: ENABLE_VOCODE_MOCK=true forces mock mode.
    if settings.enable_vocode_mock:
        return "mock"
    return settings.telephony_provider.strip().lower()


def _is_twilio_provider(provider: str) -> bool:
    return provider in {"twilio", "vocode", "vocode_twilio"}


def _is_asterisk_provider(provider: str) -> bool:
    return provider in {"asterisk", "asterisk_ami", "sip_asterisk"}


def _build_asterisk_channel(phone: str) -> str:
    template = settings.asterisk_channel_template.strip()
    if "{phone}" not in template:
        raise ValueError("ASTERISK_CHANNEL_TEMPLATE musi obsahovat placeholder {phone}.")
    return template.replace("{phone}", phone)


async def _ami_send_action(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, lines: list[str]) -> str:
    payload = "\r\n".join(lines) + "\r\n\r\n"
    writer.write(payload.encode("utf-8"))
    await writer.drain()
    return (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)).decode("utf-8", errors="ignore")


async def _start_asterisk_call(session_id: str, request: ColdCallRequest) -> tuple[str, str, str | None]:
    if (
        not settings.asterisk_ami_host
        or not settings.asterisk_ami_username
        or not settings.asterisk_ami_secret
    ):
        return "error", "Asterisk AMI credentials nejsou kompletne vyplnene.", None

    try:
        channel = _build_asterisk_channel(request.lead.phone)
    except ValueError as exc:
        return "error", str(exc), None

    reader: asyncio.StreamReader | None = None
    writer: asyncio.StreamWriter | None = None
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(settings.asterisk_ami_host, settings.asterisk_ami_port),
            timeout=10,
        )

        # Read AMI banner.
        await asyncio.wait_for(reader.readline(), timeout=5)

        login_response = await _ami_send_action(
            reader,
            writer,
            [
                "Action: Login",
                f"Username: {settings.asterisk_ami_username}",
                f"Secret: {settings.asterisk_ami_secret}",
                "Events: off",
            ],
        )
        if "Response: Success" not in login_response:
            return "error", f"Asterisk AMI login failed: {login_response.strip()}", None

        originate_response = await _ami_send_action(
            reader,
            writer,
            [
                "Action: Originate",
                f"ActionID: {session_id}",
                f"Channel: {channel}",
                f"Context: {settings.asterisk_context}",
                f"Exten: {settings.asterisk_exten}",
                f"Priority: {settings.asterisk_priority}",
                f"CallerID: {settings.asterisk_caller_id}",
                f"Timeout: {settings.asterisk_timeout_ms}",
                "Async: true",
                f"Variable: OCTOPUS_SESSION_ID={session_id}",
                f"Variable: OCTOPUS_LEAD_NAME={request.lead.name}",
                f"Variable: OCTOPUS_LEAD_PHONE={request.lead.phone}",
            ],
        )
        if "Response: Error" in originate_response:
            return "error", f"Asterisk originate failed: {originate_response.strip()}", None

        await _ami_send_action(reader, writer, ["Action: Logoff"])
        return "queued", f"Asterisk originate queued for {request.lead.phone} on {channel}", session_id
    except Exception as exc:
        return "error", f"Asterisk AMI chyba: {exc}", None
    finally:
        if writer:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


def get_call_start_twiml(session_id: str) -> str:
    session = _CALL_SESSIONS.get(session_id)
    if not session:
        return _build_twiml_end("Session nenalezena. Ukoncuji hovor.")

    lead_name = session["lead"].get("name", "")
    intro = (
        f"Dobry den {lead_name}, tady AI asistent. "
        "Volam kvuli kratke spolupraci, je ted minuta casu?"
    )
    return _build_twiml_say_and_listen(intro, _response_url(session["base_url"], session_id))


async def get_call_reply_twiml(session_id: str, speech_result: str | None) -> str:
    session = _CALL_SESSIONS.get(session_id)
    if not session:
        return _build_twiml_end("Session nenalezena. Ukoncuji hovor.")

    max_turns = max(1, settings.cold_call_max_turns)
    turns = session.get("turns", 0)
    user_text = (speech_result or "").strip()

    if not user_text:
        return _build_twiml_say_and_listen(
            "Neslysel jsem odpoved, muzete to prosim rict jeste jednou?",
            _response_url(session["base_url"], session_id),
        )

    session["history"].append({"role": "user", "content": user_text})

    if turns >= max_turns:
        return _build_twiml_end("Dekuji za vas cas. Kdyztak se ozveme pozdeji. Hezky den.")

    ai_text = await generate_chat_reply(
        message=user_text,
        history=session["history"],
        system_prompt=_system_prompt_for_session(session),
    )
    ai_text = " ".join(ai_text.split())[:420]

    session["history"].append({"role": "assistant", "content": ai_text})
    session["turns"] = turns + 1

    lower = user_text.lower()
    end_call = any(token in lower for token in ["nevolejte", "nezajem", "nemam zajem", "sbohem"])
    if end_call or session["turns"] >= max_turns:
        return _build_twiml_end(ai_text)

    return _build_twiml_say_and_listen(ai_text, _response_url(session["base_url"], session_id))


async def start_cold_call(request: ColdCallRequest) -> tuple[str, str, str, str | None]:
    """Return (status, session_id, detail, call_sid)."""
    session_id = str(uuid.uuid4())

    base_url = _normalize_base_url(settings.public_base_url) if settings.public_base_url else ""
    _CALL_SESSIONS[session_id] = {
        "lead": request.lead.model_dump(),
        "campaign_goal": request.campaign_goal,
        "history": [],
        "turns": 0,
        "base_url": base_url,
        "status": "created",
    }

    provider = _normalized_provider()

    if provider == "mock":
        detail = (
            "MOCK mode: call was not really placed. "
            f"Prepared script for lead {request.lead.name} ({request.lead.phone})."
        )
        return "queued", session_id, detail, None

    if _is_asterisk_provider(provider):
        status, detail, call_sid = await _start_asterisk_call(session_id=session_id, request=request)
        return status, session_id, detail, call_sid

    if not _is_twilio_provider(provider):
        return "error", session_id, f"Neznamy TELEPHONY_PROVIDER: {provider}", None

    if not settings.public_base_url:
        return (
            "error",
            session_id,
            "PUBLIC_BASE_URL chybi. Pro Twilio webhook je potreba verejna URL (napr. ngrok).",
            None,
        )

    if not settings.twilio_account_sid or not settings.twilio_auth_token or not settings.twilio_phone_number:
        return "error", session_id, "Twilio credentials nejsou kompletne vyplnene.", None

    base_url = _normalize_base_url(settings.public_base_url)
    _CALL_SESSIONS[session_id]["base_url"] = base_url

    twiml_url = f"{base_url}/api/cold-call/twiml/{session_id}"
    status_callback = f"{base_url}/api/cold-call/status/{session_id}"
    data = {
        "To": request.lead.phone,
        "From": settings.twilio_phone_number,
        "Url": twiml_url,
        "Method": "POST",
        "StatusCallback": status_callback,
        "StatusCallbackMethod": "POST",
        "StatusCallbackEvent": ["initiated", "ringing", "answered", "completed"],
    }

    api_url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Calls.json"
    encoded = urlencode(data, doseq=True)
    headers = {"Content-Type": "application/x-www-form-urlencoded"}

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.post(
                api_url,
                content=encoded,
                headers=headers,
                auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            _CALL_SESSIONS.pop(session_id, None)
            return "error", session_id, f"Twilio call create failed: {exc}", None

    payload = response.json()
    call_sid = payload.get("sid")
    _CALL_SESSIONS[session_id]["call_sid"] = call_sid
    detail = f"Call queued for {request.lead.phone}. Twilio SID: {call_sid}"
    return "queued", session_id, detail, call_sid


def update_call_status(session_id: str, call_status: str | None, call_sid: str | None) -> None:
    session = _CALL_SESSIONS.get(session_id)
    if not session:
        return
    if call_status:
        session["status"] = call_status
    if call_sid:
        session["call_sid"] = call_sid

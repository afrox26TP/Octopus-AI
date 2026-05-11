from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    app_name: str = "Octopus AI Caller API"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"

    telephony_provider: str = "mock"
    enable_vocode_mock: bool = True
    public_base_url: str = ""

    # Twilio (optional provider)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""

    # Asterisk AMI (low-budget provider)
    asterisk_ami_host: str = ""
    asterisk_ami_port: int = 5038
    asterisk_ami_username: str = ""
    asterisk_ami_secret: str = ""
    asterisk_channel_template: str = "PJSIP/{phone}@mytrunk"
    asterisk_context: str = "octopus-ai"
    asterisk_exten: str = "s"
    asterisk_priority: int = 1
    asterisk_caller_id: str = "Octopus AI <1000>"
    asterisk_timeout_ms: int = 45000

    cold_call_max_turns: int = 6

    model_config = SettingsConfigDict(
        env_file=str(_ENV_PATH),
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


settings = Settings()

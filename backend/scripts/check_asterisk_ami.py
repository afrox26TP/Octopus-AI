import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


async def main() -> None:
    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env")

    host = env("ASTERISK_AMI_HOST")
    port = int(env("ASTERISK_AMI_PORT", "5038"))
    username = env("ASTERISK_AMI_USERNAME")
    secret = env("ASTERISK_AMI_SECRET")

    if not host or not username or not secret:
        print("ERROR: Fill ASTERISK_AMI_HOST / ASTERISK_AMI_USERNAME / ASTERISK_AMI_SECRET in backend/.env")
        return

    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=8)
        banner = await asyncio.wait_for(reader.readline(), timeout=5)
        print("AMI banner:", banner.decode(errors="ignore").strip())

        login_action = (
            "Action: Login\r\n"
            f"Username: {username}\r\n"
            f"Secret: {secret}\r\n"
            "Events: off\r\n\r\n"
        )
        writer.write(login_action.encode("utf-8"))
        await writer.drain()

        response = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=8)
        text = response.decode(errors="ignore")
        print("AMI login response:\n", text)

        if "Response: Success" in text:
            print("OK: Asterisk AMI login succeeded")
        else:
            print("ERROR: Asterisk AMI login failed")

        writer.write(b"Action: Logoff\r\n\r\n")
        await writer.drain()
        writer.close()
        await writer.wait_closed()
    except Exception as exc:
        print(f"ERROR: Cannot connect/login to Asterisk AMI: {exc}")


if __name__ == "__main__":
    asyncio.run(main())

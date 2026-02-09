import os
from dotenv import load_dotenv

load_dotenv()

_token = os.getenv("DISCORD_TOKEN")

if _token is None:
    raise RuntimeError("❌ DISCORD_TOKEN chưa được set trong .env")

DISCORD_TOKEN: str = _token


import os
import httpx

from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv(
    "ARGUS_API_URL",
    "http://127.0.0.1:8000"
)

API_KEY = os.getenv("ARGUS_API_KEY")


async def get(endpoint):
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(
            f"{API_URL}{endpoint}",
            headers={"x-api-key": API_KEY}
        )

        response.raise_for_status()
        return response.json()


async def post(endpoint, data):
    async with httpx.AsyncClient(timeout=10) as client:

        response = await client.post(
            f"{API_URL}{endpoint}",
            headers={"x-api-key": API_KEY},
            json=data
        )

        response.raise_for_status()

        return response.json()

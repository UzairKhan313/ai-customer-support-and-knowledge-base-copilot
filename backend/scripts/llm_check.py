"""Check the LLM setup with real API calls (M31).

Run from the backend/ folder:

    uv run python -m scripts.llm_check                    # Groq first, Gemini as fallback
    uv run python -m scripts.llm_check --provider gemini  # pretend Groq is down
    uv run python -m scripts.llm_check --stream           # print the answer as it arrives
"""

import argparse
import asyncio

from app.core.config import settings
from app.services.llm import LLMService, build_providers

MESSAGES = [
    {"role": "system", "content": "You are a concise assistant. Answer in one sentence."},
    {"role": "user", "content": "What is retrieval-augmented generation?"},
]


async def main(provider: str, stream: bool) -> None:
    providers = build_providers(settings)
    print("Configured providers:", [f"{p.name} ({p.model})" for p in providers] or "none")
    if provider != "auto":
        # Simulate the other provider being down: keep only the one asked for
        providers = [p for p in providers if p.name == provider]
    service = LLMService(providers)

    if stream:
        async for piece in service.stream(MESSAGES):
            print(piece, end="", flush=True)
        print()
        return

    response = await service.complete(MESSAGES)
    print(
        f"\n[{response.provider} · {response.model} · {response.latency_ms} ms · "
        f"{response.prompt_tokens} in / {response.completion_tokens} out]"
    )
    print(response.text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=["auto", "groq", "gemini"], default="auto")
    parser.add_argument("--stream", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.provider, args.stream))

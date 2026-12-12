"""Make one chat completion request to the configured Microsoft Foundry deployment."""

import sys

from openai import APIConnectionError, APIError, APIStatusError, OpenAI

from .settings import FoundrySettings


def main() -> int:
    try:
        settings = FoundrySettings.load()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    try:
        with OpenAI(
            base_url=settings.base_url, api_key=settings.api_key, timeout=20, max_retries=0
        ) as client:
            response = client.chat.completions.create(
                model=settings.deployment,
                messages=[{"role": "user", "content": "Reply with the single word OK."}],
            )
    except APIStatusError as exc:
        print(f"Foundry returned HTTP {exc.status_code} for deployment {settings.deployment}.", file=sys.stderr)
        return 1
    except APIConnectionError:
        print("Could not reach Foundry. Check the endpoint and network connection.", file=sys.stderr)
        return 1
    except APIError as exc:
        print(f"Foundry request failed ({type(exc).__name__}).", file=sys.stderr)
        return 1

    if not response.choices or not (response.choices[0].message.content or "").strip():
        print("Foundry returned an empty chat completion.", file=sys.stderr)
        return 1
    print(f"Connected to Microsoft Foundry. Deployment {settings.deployment} returned a reply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

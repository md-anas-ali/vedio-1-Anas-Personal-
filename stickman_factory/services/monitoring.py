"""Optional Langfuse tracing. Skipped unless both Langfuse keys are set."""
import os

from stickman_factory.services.llm import model_name


def _client():
    # GitHub passes unset secrets as empty strings; remove them so defaults apply.
    for name in ("LANGFUSE_HOST", "LANGFUSE_BASE_URL"):
        if not os.getenv(name, "").strip():
            os.environ.pop(name, None)
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    from langfuse import get_client

    return get_client()


def trace(prompt: str, output=None, error: str = "") -> None:
    try:
        client = _client()
        if not client:
            return
        with client.start_as_current_observation(
            name="director-plan", as_type="generation", input=prompt,
            model=model_name(),
        ) as generation:
            generation.update(output=output, level="ERROR" if error else "DEFAULT", status_message=error or None)
        client.flush()
    except Exception as exc:
        print(f"Langfuse skipped: {exc}")

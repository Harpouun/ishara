"""python -m worker dev|start: verify the model, then register as LIVEKIT_AGENT_NAME."""

from __future__ import annotations

import logging
import sys
from functools import partial

from ishara.recognise import ModelError
from livekit.agents import AgentServer, cli
from pydantic import ValidationError

from worker.agent import entrypoint, prewarm
from worker.config import IDLE_JOB_PROCESSES, get_settings
from worker.models import model_artifacts


def main() -> None:
    try:
        settings = get_settings()
    except ValidationError as exc:
        # Field names only: values may be secrets.
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        sys.exit(f"invalid worker settings: {', '.join(fields)}")
    logging.getLogger("ishara").setLevel(settings.log_level)
    try:
        with model_artifacts(settings) as model_dir:
            server = AgentServer(
                ws_url=settings.livekit_url,
                api_key=settings.livekit_api_key.get_secret_value(),
                api_secret=settings.livekit_api_secret.get_secret_value(),
                # Job processes are spawned; partial keeps the prewarm hook picklable.
                setup_fnc=partial(prewarm, model_dir=model_dir),
                num_idle_processes=IDLE_JOB_PROCESSES,
                log_level=settings.log_level,
            )
            # Explicit dispatch: only rooms the API dispatches to get a worker.
            server.rtc_session(entrypoint, agent_name=settings.livekit_agent_name)
            cli.run_app(server)
    except ModelError as exc:
        # Before the LiveKit CLI starts there is no log handler yet, so this goes to stderr.
        sys.exit(f"MODEL_LOAD_FAILED ({settings.model_version}): {exc}")


if __name__ == "__main__":
    main()

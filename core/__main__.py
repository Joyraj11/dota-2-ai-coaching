"""Run the coach beside Dota: pipeline plus the dashboard."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import uvicorn
from capture_kit.gsi_config import DEFAULT_PORT, kit_home, load_settings

from core.api.app import ADDRESS, create_app
from core.items.advisor import ItemAdvisor
from core.pipeline import Pipeline
from core.stats.baseline import BaselineStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Dota 2 AI coach")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--recordings", type=Path, default=None)
    parser.add_argument(
        "--phone",
        action="store_true",
        help="Allow phone access on the local network. Off by default. Needs a pairing code.",
    )
    args = parser.parse_args()
    settings = load_settings()
    token = settings.token if settings else os.environ.get("DOTA_COACH_TOKEN", "")
    port = args.port or (settings.port if settings else DEFAULT_PORT)
    if not token:
        raise SystemExit("No GSI token. Run capture setup first, or set DOTA_COACH_TOKEN.")
    folder = args.recordings or (kit_home() / "recordings")
    pipeline = Pipeline(folder, token=token)
    baselines = BaselineStore(kit_home() / "opendota-cache")
    app = create_app(
        pipeline,
        token,
        host=ADDRESS,
        port=port,
        phone=args.phone,
        baseline_store=baselines,
        item_advisor=ItemAdvisor(),
    )
    bind = "0.0.0.0" if args.phone else ADDRESS  # noqa: S104
    if args.phone:
        print(f"Phone pairing code: {app.state.pairing_code}")
        print("GSI stays on localhost. Open the dashboard with ?pair=CODE")
    else:
        print(f"Dashboard: http://127.0.0.1:{port}/")
    uvicorn.run(app, host=bind, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

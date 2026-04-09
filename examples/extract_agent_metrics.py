"""
extract_agent_metrics.py
~~~~~~~~~~~~~~~~~~~~~~~~
Example: Extract Genesys Cloud agent performance metrics and save to CSV.

Usage
-----
    python examples/extract_agent_metrics.py \
        --config config/config.json \
        --start "2024-01-01" \
        --end   "2024-01-08" \
        --granularity P1D
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.genesys_cloud_connector import GenesysCloudConnector
from src.data_transformer import DataTransformer


def _configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract Genesys Cloud agent performance metrics to CSV."
    )
    parser.add_argument("--config", default="config/config.json")
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--granularity", default=None)
    parser.add_argument("--output", default=None)
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    _configure_logging(cfg.get("logging", {}).get("level", "INFO"))
    logger = logging.getLogger(__name__)

    gc_cfg = cfg["genesys_cloud"]
    ext_cfg = cfg.get("extraction", {})
    out_cfg = cfg.get("output", {})

    end_time = (
        datetime.fromisoformat(args.end.replace("Z", "+00:00"))
        if args.end
        else datetime.now(tz=timezone.utc)
    )
    if args.start:
        start_time = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
    else:
        lookback = int(ext_cfg.get("default_lookback_hours", 24))
        start_time = end_time - timedelta(hours=lookback)

    granularity = args.granularity or ext_cfg.get("granularity", "PT30M")

    logger.info(
        "Extracting agent metrics from %s to %s (granularity=%s)",
        start_time.isoformat(),
        end_time.isoformat(),
        granularity,
    )

    connector = GenesysCloudConnector(
        client_id=gc_cfg["client_id"],
        client_secret=gc_cfg["client_secret"],
        region=gc_cfg.get("region", "mypurecloud.com"),
        timeout=gc_cfg.get("timeout_seconds", 30),
    )

    user_ids = ext_cfg.get("user_ids") or None

    raw = connector.get_agent_status_aggregates(
        start_time=start_time,
        end_time=end_time,
        granularity=granularity,
        user_ids=user_ids,
    )
    logger.info("Retrieved %d raw agent aggregate results.", len(raw))

    transformer = DataTransformer()
    df = transformer.flatten_agent_status_aggregates(raw)

    out_dir = out_cfg.get("directory", "./output")
    os.makedirs(out_dir, exist_ok=True)

    file_tpl = out_cfg.get("files", {}).get(
        "agent_aggregates", "agent_aggregates_{date}.csv"
    )
    out_file = args.output or os.path.join(
        out_dir,
        file_tpl.format(date=start_time.strftime(out_cfg.get("date_format", "%Y-%m-%d"))),
    )

    df.to_csv(out_file, index=False, encoding=out_cfg.get("encoding", "utf-8-sig"))
    logger.info("✅  Saved %d rows to %s", len(df), out_file)


if __name__ == "__main__":
    main()

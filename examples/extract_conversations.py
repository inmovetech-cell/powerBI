"""
extract_conversations.py
~~~~~~~~~~~~~~~~~~~~~~~~
Example: Extract Genesys Cloud conversation details and save to CSV.

Usage
-----
    python examples/extract_conversations.py \
        --config config/config.json \
        --start "2024-01-01" \
        --end   "2024-01-02"

Or, to use the default lookback period defined in the config file:

    python examples/extract_conversations.py --config config/config.json
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

# Allow running from the project root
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
        description="Extract Genesys Cloud conversation details to CSV."
    )
    parser.add_argument(
        "--config",
        default="config/config.json",
        help="Path to the JSON configuration file (default: config/config.json)",
    )
    parser.add_argument(
        "--start",
        default=None,
        help="Start date/time in ISO 8601 (UTC), e.g. '2024-01-01' or "
             "'2024-01-01T08:00:00Z'. Defaults to config lookback.",
    )
    parser.add_argument(
        "--end",
        default=None,
        help="End date/time in ISO 8601 (UTC). Defaults to now.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output CSV file path. Defaults to the path in the config file.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    # ------------------------------------------------------------------
    # Load configuration
    # ------------------------------------------------------------------
    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    _configure_logging(cfg.get("logging", {}).get("level", "INFO"))
    logger = logging.getLogger(__name__)

    gc_cfg = cfg["genesys_cloud"]
    ext_cfg = cfg.get("extraction", {})
    out_cfg = cfg.get("output", {})

    # ------------------------------------------------------------------
    # Resolve date range
    # ------------------------------------------------------------------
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

    logger.info(
        "Extracting conversations from %s to %s",
        start_time.isoformat(),
        end_time.isoformat(),
    )

    # ------------------------------------------------------------------
    # Connect and extract
    # ------------------------------------------------------------------
    connector = GenesysCloudConnector(
        client_id=gc_cfg["client_id"],
        client_secret=gc_cfg["client_secret"],
        region=gc_cfg.get("region", "mypurecloud.com"),
        timeout=gc_cfg.get("timeout_seconds", 30),
    )

    raw_conversations = connector.get_conversation_details(
        start_time=start_time,
        end_time=end_time,
    )
    logger.info("Retrieved %d raw conversation records.", len(raw_conversations))

    # ------------------------------------------------------------------
    # Transform
    # ------------------------------------------------------------------
    transformer = DataTransformer()
    df = transformer.flatten_conversations(raw_conversations)
    df = transformer.add_date_columns(df, "conversation_start", prefix="date")

    # ------------------------------------------------------------------
    # Save to CSV
    # ------------------------------------------------------------------
    out_dir = out_cfg.get("directory", "./output")
    os.makedirs(out_dir, exist_ok=True)

    file_tpl = out_cfg.get("files", {}).get(
        "conversations", "conversations_{date}.csv"
    )
    out_file = args.output or os.path.join(
        out_dir,
        file_tpl.format(date=start_time.strftime(out_cfg.get("date_format", "%Y-%m-%d"))),
    )

    df.to_csv(out_file, index=False, encoding=out_cfg.get("encoding", "utf-8-sig"))
    logger.info("✅  Saved %d rows to %s", len(df), out_file)


if __name__ == "__main__":
    main()

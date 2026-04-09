"""
data_transformer.py
~~~~~~~~~~~~~~~~~~~
Transform raw Genesys Cloud API responses into flat, analysis-ready
pandas DataFrames suitable for import into Power BI.

Each public method on :class:`DataTransformer` accepts the raw list-of-dicts
returned by :class:`~src.genesys_cloud_connector.GenesysCloudConnector` and
returns a :class:`pandas.DataFrame`.

Column-name conventions
-----------------------
* Snake_case for all column names.
* Timestamps are returned as timezone-aware ``datetime64[ns, UTC]``.
* Durations are expressed in **seconds** (float) unless the column name
  contains ``_ms`` (milliseconds) or ``_min`` (minutes).

Usage::

    from src.genesys_cloud_connector import GenesysCloudConnector
    from src.data_transformer import DataTransformer
    from datetime import datetime, timedelta

    connector = GenesysCloudConnector(client_id="…", client_secret="…")
    transformer = DataTransformer()

    raw = connector.get_conversation_details(
        datetime.utcnow() - timedelta(hours=8),
        datetime.utcnow(),
    )
    df = transformer.flatten_conversations(raw)
    df.to_csv("conversations.csv", index=False, encoding="utf-8-sig")
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)


class DataTransformer:
    """Convert Genesys Cloud API payloads into Power BI-ready DataFrames."""

    # ------------------------------------------------------------------
    # Conversations
    # ------------------------------------------------------------------

    def flatten_conversations(
        self, conversations: List[Dict[str, Any]]
    ) -> pd.DataFrame:
        """Flatten conversation detail records into a wide DataFrame.

        Each row represents one **conversation**. Participant-level and
        segment-level data is aggregated (e.g. total talk time, ACW time).

        Parameters
        ----------
        conversations:
            Raw list returned by
            :meth:`~src.genesys_cloud_connector.GenesysCloudConnector.get_conversation_details`.

        Returns
        -------
        pandas.DataFrame
            One row per conversation with the following columns (among others):

            * ``conversation_id``
            * ``conversation_start``  – UTC datetime
            * ``conversation_end``    – UTC datetime
            * ``duration_seconds``
            * ``media_type``
            * ``queue_id``
            * ``queue_name``
            * ``agent_id``
            * ``agent_name``
            * ``direction``
            * ``disconnected_reason``
            * ``talk_time_seconds``
            * ``hold_time_seconds``
            * ``acw_time_seconds``
            * ``handle_time_seconds``
            * ``wrapup_code``
            * ``dnis``
            * ``ani``
            * ``answered``
            * ``abandoned``
        """
        rows: List[Dict[str, Any]] = []
        for conv in conversations:
            row = self._parse_conversation(conv)
            rows.append(row)

        df = pd.DataFrame(rows)
        if df.empty:
            return df

        # Parse timestamps
        for col in ("conversation_start", "conversation_end"):
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

        df = df.sort_values("conversation_start", ignore_index=True)
        logger.debug("Flattened %d conversations into DataFrame.", len(df))
        return df

    def _parse_conversation(self, conv: Dict[str, Any]) -> Dict[str, Any]:
        """Extract key fields from a single conversation record."""
        row: Dict[str, Any] = {
            "conversation_id": conv.get("conversationId"),
            "conversation_start": conv.get("conversationStart"),
            "conversation_end": conv.get("conversationEnd"),
            "media_type": None,
            "direction": None,
            "dnis": None,
            "ani": None,
            "disconnected_reason": None,
            "queue_id": None,
            "queue_name": None,
            "agent_id": None,
            "agent_name": None,
            "talk_time_seconds": 0.0,
            "hold_time_seconds": 0.0,
            "acw_time_seconds": 0.0,
            "handle_time_seconds": 0.0,
            "wrapup_code": None,
            "answered": False,
            "abandoned": False,
        }

        # Derive duration
        start = row["conversation_start"]
        end = row["conversation_end"]
        if start and end:
            try:
                s = pd.Timestamp(start, tz="UTC")
                e = pd.Timestamp(end, tz="UTC")
                row["duration_seconds"] = max((e - s).total_seconds(), 0.0)
            except Exception:
                row["duration_seconds"] = None
        else:
            row["duration_seconds"] = None

        participants: List[Dict[str, Any]] = conv.get("participants", [])
        for participant in participants:
            purpose = participant.get("purpose", "")
            sessions: List[Dict[str, Any]] = participant.get("sessions", [])

            for session in sessions:
                # Media type – take the first non-null value found
                if row["media_type"] is None:
                    row["media_type"] = session.get("mediaType")
                if row["direction"] is None:
                    row["direction"] = session.get("direction")
                if row["dnis"] is None:
                    row["dnis"] = session.get("dnis")
                if row["ani"] is None:
                    row["ani"] = session.get("ani")
                if row["disconnected_reason"] is None:
                    row["disconnected_reason"] = session.get("disconnectType")

                segments: List[Dict[str, Any]] = session.get("segments", [])
                for seg in segments:
                    seg_type = seg.get("segmentType", "")
                    duration_ms: int = seg.get("durationMs", 0) or 0
                    duration_s = duration_ms / 1000.0

                    if seg_type == "interact":
                        row["talk_time_seconds"] += duration_s
                    elif seg_type == "hold":
                        row["hold_time_seconds"] += duration_s
                    elif seg_type == "wrapup":
                        row["acw_time_seconds"] += duration_s
                        if row["wrapup_code"] is None:
                            row["wrapup_code"] = seg.get("wrapUpCode")

            # Queue info (from the acd/queue participant)
            if purpose in ("acd", "ivr"):
                if row["queue_id"] is None:
                    row["queue_id"] = participant.get("queueId")
                if row["queue_name"] is None:
                    row["queue_name"] = participant.get("queueName")

            # Agent info (from the agent participant)
            if purpose == "agent":
                if row["agent_id"] is None:
                    row["agent_id"] = participant.get("userId")
                if row["agent_name"] is None:
                    row["agent_name"] = participant.get("participantName")

        # Handle time = talk + hold + acw
        row["handle_time_seconds"] = (
            row["talk_time_seconds"]
            + row["hold_time_seconds"]
            + row["acw_time_seconds"]
        )

        # Answered / abandoned flags
        row["answered"] = row["talk_time_seconds"] > 0
        row["abandoned"] = (
            not row["answered"] and row["disconnected_reason"] == "peer"
        )

        return row

    # ------------------------------------------------------------------
    # Queue observations (real-time)
    # ------------------------------------------------------------------

    def flatten_queue_observations(
        self, observations: List[Dict[str, Any]]
    ) -> pd.DataFrame:
        """Flatten real-time queue observation metrics.

        Parameters
        ----------
        observations:
            Raw list returned by
            :meth:`~src.genesys_cloud_connector.GenesysCloudConnector.get_queue_observations`.

        Returns
        -------
        pandas.DataFrame
            One row per queue with observation metric columns prefixed by ``o_``.
        """
        rows: List[Dict[str, Any]] = []
        for obs in observations:
            group: Dict[str, Any] = obs.get("group", {})
            row: Dict[str, Any] = {
                "queue_id": group.get("queueId"),
                "media_type": group.get("mediaType"),
            }
            for metric_data in obs.get("data", []):
                metric_name = metric_data.get("metric", "unknown").lower()
                stats: Dict[str, Any] = metric_data.get("stats", {})
                row[f"o_{metric_name}_count"] = stats.get("count")
                row[f"o_{metric_name}_sum"] = stats.get("sum")
            rows.append(row)

        df = pd.DataFrame(rows)
        logger.debug("Flattened %d queue observation records.", len(df))
        return df

    # ------------------------------------------------------------------
    # Queue aggregates
    # ------------------------------------------------------------------

    def flatten_queue_aggregates(
        self, aggregates: List[Dict[str, Any]]
    ) -> pd.DataFrame:
        """Flatten queue aggregate metrics into a long-format DataFrame.

        Parameters
        ----------
        aggregates:
            Raw list returned by
            :meth:`~src.genesys_cloud_connector.GenesysCloudConnector.get_queue_aggregates`.

        Returns
        -------
        pandas.DataFrame
            Columns:

            * ``queue_id``
            * ``media_type``
            * ``interval_start``  – UTC datetime
            * ``interval_end``    – UTC datetime
            * One column per metric (e.g. ``n_offered``, ``t_handle_seconds``)
        """
        rows: List[Dict[str, Any]] = []
        for result in aggregates:
            group: Dict[str, Any] = result.get("group", {})
            base: Dict[str, Any] = {
                "queue_id": group.get("queueId"),
                "media_type": group.get("mediaType"),
            }
            for interval_data in result.get("data", []):
                row = {
                    **base,
                    "interval_start": interval_data.get("interval", "/").split("/")[0],
                    "interval_end": interval_data.get("interval", "/").split("/")[1],
                }
                for metric_data in interval_data.get("metrics", []):
                    name = metric_data.get("metric", "unknown").lower()
                    stats: Dict[str, Any] = metric_data.get("stats", {})
                    if name.startswith("n"):
                        row[name] = stats.get("count", 0)
                    elif name.startswith("t"):
                        # Convert ms → seconds
                        row[f"{name}_seconds"] = (stats.get("sum", 0) or 0) / 1000.0
                        row[f"{name}_avg_seconds"] = (
                            (stats.get("sum", 0) or 0) / max(stats.get("count", 1), 1)
                        ) / 1000.0
                    else:
                        row[name] = stats.get("count")
                rows.append(row)

        df = pd.DataFrame(rows)
        if not df.empty:
            for col in ("interval_start", "interval_end"):
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

        logger.debug("Flattened %d queue aggregate intervals.", len(df))
        return df

    # ------------------------------------------------------------------
    # Agent status aggregates
    # ------------------------------------------------------------------

    def flatten_agent_status_aggregates(
        self, aggregates: List[Dict[str, Any]]
    ) -> pd.DataFrame:
        """Flatten agent status / presence aggregate metrics.

        Parameters
        ----------
        aggregates:
            Raw list returned by
            :meth:`~src.genesys_cloud_connector.GenesysCloudConnector.get_agent_status_aggregates`.

        Returns
        -------
        pandas.DataFrame
            Columns:

            * ``user_id``
            * ``interval_start``  – UTC datetime
            * ``interval_end``    – UTC datetime
            * ``t_agent_routing_status_seconds``
            * ``t_organization_presence_seconds``
            * ``t_system_presence_seconds``
        """
        rows: List[Dict[str, Any]] = []
        for result in aggregates:
            group: Dict[str, Any] = result.get("group", {})
            user_id = group.get("userId")
            for interval_data in result.get("data", []):
                interval = interval_data.get("interval", "/")
                parts = interval.split("/")
                row: Dict[str, Any] = {
                    "user_id": user_id,
                    "interval_start": parts[0] if len(parts) > 0 else None,
                    "interval_end": parts[1] if len(parts) > 1 else None,
                }
                for metric_data in interval_data.get("metrics", []):
                    name = metric_data.get("metric", "unknown").lower()
                    stats: Dict[str, Any] = metric_data.get("stats", {})
                    row[f"{name}_seconds"] = (stats.get("sum", 0) or 0) / 1000.0
                rows.append(row)

        df = pd.DataFrame(rows)
        if not df.empty:
            for col in ("interval_start", "interval_end"):
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

        logger.debug("Flattened %d agent status interval rows.", len(df))
        return df

    # ------------------------------------------------------------------
    # Reference data
    # ------------------------------------------------------------------

    def flatten_queues(self, queues: List[Dict[str, Any]]) -> pd.DataFrame:
        """Flatten queue reference data.

        Parameters
        ----------
        queues:
            Raw list returned by
            :meth:`~src.genesys_cloud_connector.GenesysCloudConnector.get_queues`.

        Returns
        -------
        pandas.DataFrame
            Columns: ``queue_id``, ``queue_name``, ``division_id``,
            ``division_name``, ``media_settings``, ``member_count``.
        """
        rows = [
            {
                "queue_id": q.get("id"),
                "queue_name": q.get("name"),
                "division_id": (q.get("division") or {}).get("id"),
                "division_name": (q.get("division") or {}).get("name"),
                "member_count": q.get("memberCount"),
                "description": q.get("description"),
            }
            for q in queues
        ]
        return pd.DataFrame(rows)

    def flatten_users(self, users: List[Dict[str, Any]]) -> pd.DataFrame:
        """Flatten user/agent reference data.

        Parameters
        ----------
        users:
            Raw list returned by
            :meth:`~src.genesys_cloud_connector.GenesysCloudConnector.get_users`.

        Returns
        -------
        pandas.DataFrame
            Columns: ``user_id``, ``username``, ``name``, ``email``,
            ``department``, ``title``, ``manager_id``, ``division_id``.
        """
        rows = [
            {
                "user_id": u.get("id"),
                "username": u.get("username"),
                "name": u.get("name"),
                "email": u.get("email"),
                "department": u.get("department"),
                "title": u.get("title"),
                "manager_id": (u.get("manager") or {}).get("id"),
                "division_id": (u.get("division") or {}).get("id"),
                "division_name": (u.get("division") or {}).get("name"),
            }
            for u in users
        ]
        return pd.DataFrame(rows)

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def add_date_columns(
        df: pd.DataFrame, timestamp_col: str, prefix: Optional[str] = None
    ) -> pd.DataFrame:
        """Add convenience date/time breakdown columns to a DataFrame.

        Adds ``year``, ``month``, ``day``, ``hour``, ``weekday``, and
        ``week_of_year`` columns derived from *timestamp_col*.

        Parameters
        ----------
        df:
            DataFrame containing *timestamp_col*.
        timestamp_col:
            Name of the column containing UTC timestamps.
        prefix:
            Optional column name prefix (default: the value of *timestamp_col*).

        Returns
        -------
        pandas.DataFrame
            The input DataFrame with additional date/time columns.
        """
        if timestamp_col not in df.columns:
            return df

        prefix = prefix or timestamp_col
        ts = pd.to_datetime(df[timestamp_col], utc=True)
        df[f"{prefix}_year"] = ts.dt.year
        df[f"{prefix}_month"] = ts.dt.month
        df[f"{prefix}_day"] = ts.dt.day
        df[f"{prefix}_hour"] = ts.dt.hour
        df[f"{prefix}_weekday"] = ts.dt.day_name()
        df[f"{prefix}_week_of_year"] = ts.dt.isocalendar().week.astype(int)
        return df

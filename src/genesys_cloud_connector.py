"""
genesys_cloud_connector.py
~~~~~~~~~~~~~~~~~~~~~~~~~~
Authenticated REST client for the Genesys Cloud Public API.

Supports:
  - OAuth 2.0 Client Credentials grant
  - Automatic token refresh
  - Pagination (cursor-based and offset-based)
  - Analytics API  (conversation details, queue observations, agent status)
  - Routing API    (queues, skills)
  - Users API      (agents)
  - Conversations API (real-time data)

Usage::

    from src.genesys_cloud_connector import GenesysCloudConnector
    from datetime import datetime, timedelta

    connector = GenesysCloudConnector(
        client_id="YOUR_CLIENT_ID",
        client_secret="YOUR_CLIENT_SECRET",
        region="mypurecloud.com",
    )

    end   = datetime.utcnow()
    start = end - timedelta(hours=24)
    data  = connector.get_conversation_details(start, end)
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Generator, List, Optional

import requests

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_TOKEN_EXPIRY_BUFFER_SECONDS = 60  # Refresh token this many seconds before expiry
_DEFAULT_PAGE_SIZE = 100
_MAX_RETRIES = 3
_BACKOFF_FACTOR = 2  # Exponential back-off multiplier

# Analytics API allows at most 100 predicates per query interval
_ANALYTICS_MAX_INTERVAL_DAYS = 7


class GenesysCloudConnector:
    """REST client for the Genesys Cloud Public API.

    Parameters
    ----------
    client_id:
        OAuth 2.0 Client ID obtained from Admin → Integrations → OAuth.
    client_secret:
        Corresponding Client Secret.
    region:
        Genesys Cloud region base URL, e.g. ``mypurecloud.com``.
    timeout:
        HTTP request timeout in seconds (default: 30).
    """

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        region: str = "mypurecloud.com",
        timeout: int = 30,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._region = region.rstrip("/")
        self._timeout = timeout

        self._base_url = f"https://api.{self._region}"
        self._login_url = f"https://login.{self._region}/oauth/token"

        self._access_token: Optional[str] = None
        self._token_expiry: float = 0.0

        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def _ensure_token(self) -> None:
        """Obtain or refresh the OAuth 2.0 access token if needed."""
        if self._access_token and time.time() < self._token_expiry:
            return

        logger.debug("Requesting new OAuth token from %s", self._login_url)
        response = requests.post(
            self._login_url,
            data={"grant_type": "client_credentials"},
            auth=(self._client_id, self._client_secret),
            timeout=self._timeout,
        )
        response.raise_for_status()
        payload = response.json()

        self._access_token = payload["access_token"]
        expires_in = int(payload.get("expires_in", 86400))
        self._token_expiry = time.time() + expires_in - _TOKEN_EXPIRY_BUFFER_SECONDS
        self._session.headers.update(
            {"Authorization": f"Bearer {self._access_token}"}
        )
        logger.debug("OAuth token acquired, expires in %d seconds.", expires_in)

    # ------------------------------------------------------------------
    # Low-level HTTP helpers
    # ------------------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Send an authenticated HTTP request with retry logic.

        Parameters
        ----------
        method:
            HTTP verb (``GET``, ``POST``, …).
        path:
            API path starting with ``/``, e.g. ``/api/v2/users``.
        **kwargs:
            Additional keyword arguments forwarded to :meth:`requests.Session.request`.

        Returns
        -------
        dict
            Parsed JSON response body.

        Raises
        ------
        requests.HTTPError
            When the server returns a 4xx/5xx status that persists after retries.
        """
        url = f"{self._base_url}{path}"
        last_exception: Optional[Exception] = None

        for attempt in range(1, _MAX_RETRIES + 1):
            self._ensure_token()
            try:
                response = self._session.request(
                    method, url, timeout=self._timeout, **kwargs
                )
                if response.status_code == 429:
                    retry_after = int(response.headers.get("Retry-After", 5))
                    logger.warning(
                        "Rate limited. Waiting %d seconds (attempt %d/%d).",
                        retry_after,
                        attempt,
                        _MAX_RETRIES,
                    )
                    time.sleep(retry_after)
                    continue

                response.raise_for_status()
                return response.json() if response.content else {}

            except requests.HTTPError as exc:
                if exc.response is not None and exc.response.status_code < 500:
                    raise
                last_exception = exc
                wait = _BACKOFF_FACTOR ** (attempt - 1)
                logger.warning(
                    "Server error on attempt %d/%d. Retrying in %d s. %s",
                    attempt,
                    _MAX_RETRIES,
                    wait,
                    exc,
                )
                time.sleep(wait)

        raise last_exception  # type: ignore[misc]

    def _paginate_post(
        self,
        path: str,
        body: Dict[str, Any],
        results_key: str,
        page_size: int = _DEFAULT_PAGE_SIZE,
    ) -> Generator[Dict[str, Any], None, None]:
        """Yield individual result items from a POST-based paginated endpoint."""
        body = {**body, "paging": {"pageSize": page_size, "pageNumber": 1}}
        while True:
            data = self._request("POST", path, json=body)
            results = data.get(results_key, [])
            yield from results

            total_hits = data.get("totalHits", 0)
            page_number = body["paging"]["pageNumber"]
            if page_number * page_size >= total_hits:
                break
            body["paging"]["pageNumber"] += 1

    # ------------------------------------------------------------------
    # Analytics API
    # ------------------------------------------------------------------

    def get_conversation_details(
        self,
        start_time: datetime,
        end_time: datetime,
        filters: Optional[List[Dict[str, Any]]] = None,
        page_size: int = _DEFAULT_PAGE_SIZE,
    ) -> List[Dict[str, Any]]:
        """Fetch conversation details from the Analytics API.

        Parameters
        ----------
        start_time:
            Query window start (UTC).
        end_time:
            Query window end (UTC).
        filters:
            Optional list of Genesys Cloud Analytics filter predicates.
        page_size:
            Number of records per page (max 100).

        Returns
        -------
        list of dict
            Raw conversation detail records.
        """
        body: Dict[str, Any] = {
            "interval": self._format_interval(start_time, end_time),
            "order": "asc",
            "orderBy": "conversationStart",
            "segmentFilters": filters or [],
        }

        results: List[Dict[str, Any]] = []
        for record in self._paginate_post(
            "/api/v2/analytics/conversations/details/query",
            body,
            "conversations",
            page_size,
        ):
            results.append(record)

        logger.info("Retrieved %d conversation detail records.", len(results))
        return results

    def get_queue_observations(
        self,
        queue_ids: Optional[List[str]] = None,
        metrics: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch real-time queue observation metrics.

        Parameters
        ----------
        queue_ids:
            List of queue IDs to filter. If ``None``, returns all queues.
        metrics:
            List of metric names to include (e.g. ``["oWaiting", "oInteracting"]``).
            If ``None``, returns all available metrics.

        Returns
        -------
        list of dict
            Queue observation records.
        """
        body: Dict[str, Any] = {
            "filter": {
                "type": "or",
                "predicates": [
                    {"dimension": "queueId", "value": qid}
                    for qid in (queue_ids or [])
                ],
            },
            "metrics": metrics or [
                "oWaiting",
                "oInteracting",
                "oAlerting",
                "oOnQueueUsers",
                "oOffQueueUsers",
                "oUserPresences",
                "oActiveUsers",
            ],
        }

        # If no queue filter, remove the predicates so the API returns all queues
        if not queue_ids:
            body["filter"]["predicates"] = []

        data = self._request(
            "POST",
            "/api/v2/analytics/queues/observations/query",
            json=body,
        )
        results: List[Dict[str, Any]] = data.get("results", [])
        logger.info("Retrieved observations for %d queues.", len(results))
        return results

    def get_agent_status_aggregates(
        self,
        start_time: datetime,
        end_time: datetime,
        granularity: str = "PT30M",
        user_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch aggregated agent status (presence / activity) metrics.

        Parameters
        ----------
        start_time:
            Aggregation window start (UTC).
        end_time:
            Aggregation window end (UTC).
        granularity:
            ISO 8601 duration for granularity buckets (default ``PT30M``).
        user_ids:
            Optional list of user IDs to filter.

        Returns
        -------
        list of dict
            Aggregated agent status records.
        """
        predicates = (
            [{"dimension": "userId", "value": uid} for uid in user_ids]
            if user_ids
            else []
        )

        body: Dict[str, Any] = {
            "interval": self._format_interval(start_time, end_time),
            "granularity": granularity,
            "groupBy": ["userId"],
            "filter": {
                "type": "or",
                "predicates": predicates,
            },
            "metrics": [
                "tAgentRoutingStatus",
                "tOrganizationPresence",
                "tSystemPresence",
            ],
        }

        data = self._request(
            "POST",
            "/api/v2/analytics/users/aggregates/query",
            json=body,
        )
        results: List[Dict[str, Any]] = data.get("results", [])
        logger.info("Retrieved status aggregates for %d agents.", len(results))
        return results

    def get_queue_aggregates(
        self,
        start_time: datetime,
        end_time: datetime,
        granularity: str = "PT30M",
        queue_ids: Optional[List[str]] = None,
        media_types: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch aggregated queue performance metrics.

        Parameters
        ----------
        start_time:
            Aggregation window start (UTC).
        end_time:
            Aggregation window end (UTC).
        granularity:
            ISO 8601 duration for granularity buckets (default ``PT30M``).
        queue_ids:
            Optional list of queue IDs to filter.
        media_types:
            Optional list of media types (``voice``, ``chat``, ``email``, …).

        Returns
        -------
        list of dict
            Aggregated queue performance records.
        """
        predicates: List[Dict[str, Any]] = []
        if queue_ids:
            predicates += [
                {"dimension": "queueId", "value": qid} for qid in queue_ids
            ]
        if media_types:
            predicates += [
                {"dimension": "mediaType", "value": mt} for mt in media_types
            ]

        body: Dict[str, Any] = {
            "interval": self._format_interval(start_time, end_time),
            "granularity": granularity,
            "groupBy": ["queueId", "mediaType"],
            "filter": {
                "type": "and",
                "predicates": predicates,
            },
            "metrics": [
                "nOffered",
                "nAnswered",
                "nAbandoned",
                "tAbandon",
                "tAnswered",
                "tHandle",
                "tTalk",
                "tAcw",
                "tHeld",
                "oWaiting",
                "oInteracting",
                "tServiceLevel",
                "nConnected",
            ],
        }

        data = self._request(
            "POST",
            "/api/v2/analytics/queues/aggregates/query",
            json=body,
        )
        results: List[Dict[str, Any]] = data.get("results", [])
        logger.info(
            "Retrieved queue aggregates for %d queue/media combinations.", len(results)
        )
        return results

    # ------------------------------------------------------------------
    # Routing API
    # ------------------------------------------------------------------

    def get_queues(self, page_size: int = _DEFAULT_PAGE_SIZE) -> List[Dict[str, Any]]:
        """Return all routing queues.

        Parameters
        ----------
        page_size:
            Number of records per page (max 100).

        Returns
        -------
        list of dict
            Queue objects.
        """
        queues: List[Dict[str, Any]] = []
        page = 1
        while True:
            data = self._request(
                "GET",
                "/api/v2/routing/queues",
                params={"pageSize": page_size, "pageNumber": page},
            )
            queues.extend(data.get("entities", []))
            if page * page_size >= data.get("total", 0):
                break
            page += 1

        logger.info("Retrieved %d queues.", len(queues))
        return queues

    def get_skills(self, page_size: int = _DEFAULT_PAGE_SIZE) -> List[Dict[str, Any]]:
        """Return all routing skills.

        Parameters
        ----------
        page_size:
            Number of records per page (max 100).

        Returns
        -------
        list of dict
            Skill objects.
        """
        skills: List[Dict[str, Any]] = []
        page = 1
        while True:
            data = self._request(
                "GET",
                "/api/v2/routing/skills",
                params={"pageSize": page_size, "pageNumber": page},
            )
            skills.extend(data.get("entities", []))
            if page * page_size >= data.get("total", 0):
                break
            page += 1

        logger.info("Retrieved %d skills.", len(skills))
        return skills

    # ------------------------------------------------------------------
    # Users API
    # ------------------------------------------------------------------

    def get_users(
        self,
        expand: Optional[List[str]] = None,
        page_size: int = _DEFAULT_PAGE_SIZE,
    ) -> List[Dict[str, Any]]:
        """Return all active users (agents).

        Parameters
        ----------
        expand:
            Optional list of sub-resources to embed
            (e.g. ``["skills", "queues", "groups", "profileSkills"]``).
        page_size:
            Number of records per page (max 100).

        Returns
        -------
        list of dict
            User/agent objects.
        """
        params: Dict[str, Any] = {"pageSize": page_size, "pageNumber": 1}
        if expand:
            params["expand"] = expand

        users: List[Dict[str, Any]] = []
        while True:
            data = self._request("GET", "/api/v2/users", params=params)
            users.extend(data.get("entities", []))
            if params["pageNumber"] * page_size >= data.get("total", 0):
                break
            params["pageNumber"] += 1

        logger.info("Retrieved %d users.", len(users))
        return users

    # ------------------------------------------------------------------
    # Conversations API
    # ------------------------------------------------------------------

    def get_conversation(self, conversation_id: str) -> Dict[str, Any]:
        """Return full detail for a single conversation.

        Parameters
        ----------
        conversation_id:
            The conversation UUID.

        Returns
        -------
        dict
            Conversation object with all participants and segments.
        """
        return self._request("GET", f"/api/v2/conversations/{conversation_id}")

    # ------------------------------------------------------------------
    # Utility helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _format_interval(start: datetime, end: datetime) -> str:
        """Return an ISO 8601 interval string accepted by the Analytics API.

        Both datetimes are normalised to UTC.
        """

        def _to_utc_iso(dt: datetime) -> str:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

        return f"{_to_utc_iso(start)}/{_to_utc_iso(end)}"

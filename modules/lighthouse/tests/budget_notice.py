"""A Google budget notice as Pub/Sub delivers it, made up: the one fixture of billing_unlink_test.py, which wraps it in the
event a Cloud Run function gets, and burst_notices_test.py, which takes the message alone. Standard library only."""
from __future__ import annotations

import base64
import json

EVENT_TYPE = "google.cloud.pubsub.topic.v1.messagePublished"
ACCT_B = "000000-111111-222222"
ACCT_A = "000000-333333-444444"
HOST_PROJ = "example-ops-host"
SOURCE = f"//pubsub.googleapis.com/projects/{HOST_PROJ}/topics/spend-guard-budget"
SUB = f"projects/{HOST_PROJ}/subscriptions/spend-guard-unlink"
BUDGET_ID = "budget-b-net"


def make_event(
    *, cost: object = 0.01, include_cost: bool = True, forecast: float | None = None,
    account: str = ACCT_B, budget_id: str = BUDGET_ID, schema: str = "1.0", currency: str = "USD",
    source: str = SOURCE, subscription: str = SUB, event_type: str = EVENT_TYPE,
    message_id: str = "msg-1", publish_time: str = "2026-12-16T12:00:00Z",
    interval_start: str = "2026-12-01T08:00:00Z", display_name: str = "spend-guard: net after credits",
    raw_data: str | None = None,
) -> dict:
    payload: dict = {"budgetDisplayName": display_name, "costIntervalStart": interval_start,
                     "budgetAmount": 1.0, "budgetAmountType": "SPECIFIED_AMOUNT", "currencyCode": currency}
    if include_cost:
        payload["costAmount"] = cost
    if forecast is not None:
        payload["forecastThresholdExceeded"] = forecast
    data_b64 = raw_data if raw_data is not None else base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    return {
        "type": event_type, "source": source, "id": f"ce-{message_id}",
        "data": {"subscription": subscription, "message": {
            "messageId": message_id, "publishTime": publish_time,
            "attributes": {"billingAccountId": account, "budgetId": budget_id, "schemaVersion": schema},
            "data": data_b64,
        }},
    }

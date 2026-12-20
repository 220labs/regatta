#!/usr/bin/env python3
"""Stand-in suite for modules/lighthouse/billing-unlink/main.py (spend-guard S4).

Covers zero, forecast, positive (disarmed default and armed), wrong source, mixed scope,
replay, partial success, already unlinked, access refusal, retry, REST client contract,
config loading, CloudEvent entry point and IAM role specification. No network or GCP calls.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock
import urllib.error

MOD_DIR = Path(__file__).resolve().parents[1] / "billing-unlink"
_SPEC = importlib.util.spec_from_file_location("billing_unlink_main", MOD_DIR / "main.py")
assert _SPEC and _SPEC.loader
unlink = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(unlink)

ACCT_B = "000000-111111-222222"
ACCT_A = "000000-333333-444444"
CI_ONE = "example-ci-one"
CI_TWO = "example-ci-two"
YARD = "example-yard-box"
HOST_PROJ = "example-ops-host"
SOURCE = f"//pubsub.googleapis.com/projects/{HOST_PROJ}/topics/spend-guard-budget"
SUB = f"projects/{HOST_PROJ}/subscriptions/spend-guard-unlink"
BUDGET_ID = "budget-b-net"
BASE_CFG = {
    "billing_account_id": ACCT_B,
    "budget_id": BUDGET_ID,
    "expected_source": SOURCE,
    "expected_subscription": SUB,
    "target_projects": [CI_ONE, CI_TWO],
    "excluded_projects": [YARD],
    "budget_display_name": "spend-guard: net after credits",
}


def make_event(
    *, cost: object = 0.01, include_cost: bool = True, forecast: float | None = None,
    account: str = ACCT_B, budget_id: str = BUDGET_ID, schema: str = "1.0", currency: str = "USD",
    source: str = SOURCE, subscription: str = SUB, event_type: str = unlink.EVENT_TYPE,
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


class StubBillingClient:
    """In-memory Cloud Billing stand-in with scripted responses, failures and call log."""

    def __init__(self, links: dict[str, str | None], *, labels: dict[str, dict[str, str]] | None = None) -> None:
        self.links = dict(links)
        self.labels = ({p: {"spend-guard-role": "ci-only"} for p in links}
                       if labels is None else dict(labels))
        self.calls: list[tuple[str, str]] = []
        self.get_script: dict[str, list[object]] = {}
        self.disable_script: dict[str, list[object]] = {}
        self.omitted_proto3: set[str] = set()
        self.keep_attached: set[str] = set()

    def get_billing_info(self, project: str) -> dict:
        self.calls.append(("get", project))
        if self.get_script.get(project):
            nxt = self.get_script[project].pop(0)
            if isinstance(nxt, BaseException):
                raise nxt
            assert isinstance(nxt, dict)
            return nxt
        acct = self.links.get(project)
        if acct is None:
            if project in self.omitted_proto3:
                return {"name": f"projects/{project}/billingInfo", "projectId": project}
            return {"name": f"projects/{project}/billingInfo", "projectId": project,
                    "billingAccountName": "", "billingEnabled": False}
        return {"name": f"projects/{project}/billingInfo", "projectId": project,
                "billingAccountName": f"billingAccounts/{acct}", "billingEnabled": True}

    def disable_billing(self, project: str) -> dict:
        self.calls.append(("disable", project))
        if self.disable_script.get(project):
            nxt = self.disable_script[project].pop(0)
            if isinstance(nxt, BaseException):
                raise nxt
            assert isinstance(nxt, dict)
            return nxt
        if project not in self.keep_attached:
            self.links[project] = None
        return self.get_billing_info_raw(project)

    def get_billing_info_raw(self, project: str) -> dict:
        acct = self.links.get(project)
        return {"name": f"projects/{project}/billingInfo", "projectId": project,
                "billingAccountName": "" if acct is None else f"billingAccounts/{acct}",
                "billingEnabled": acct is not None}

    def get_project(self, project: str) -> dict:
        self.calls.append(("project", project))
        return {"projectId": project, "labels": self.labels.get(project, {})}


class FakeCloudEvent:
    """Minimal stand-in matching cloudevents.http.CloudEvent attribute/mapping shape."""

    def __init__(self, raw: dict) -> None:
        self._attrs = {"type": raw["type"], "source": raw["source"], "id": raw["id"]}
        self.data = raw["data"]

    def get(self, key: str, default: object = None) -> object:
        return self._attrs.get(key, default)


class BillingUnlinkTest(unittest.TestCase):
    def run_case(
        self,
        event: object,
        *,
        cfg: dict | None = None,
        client: StubBillingClient | None = None,
        authenticated: bool = True,
        seen: OrderedDict | None = None,
    ) -> tuple[dict, list[dict], list[dict], list[float], StubBillingClient]:
        c = client if client is not None else StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        logs: list[dict] = []
        alarms: list[dict] = []
        sleeps: list[float] = []
        res = unlink.handle_notification(
            event, BASE_CFG if cfg is None else cfg, c,
            authenticated=authenticated, seen=seen,
            log_fn=logs.append, alarm_fn=alarms.append, sleep=sleeps.append,
        )
        return res, logs, alarms, sleeps, c

    def test_zero_and_non_positive_cost(self) -> None:
        for amount, want_reason in ((0, "zero_cost"), (0.0, "zero_cost"), (-0.05, "non_positive_cost")):
            res, logs, alarms, _, client = self.run_case(make_event(cost=amount), cfg=dict(BASE_CFG, armed=True))
            self.assertEqual((res["action"], res["reason"], res["alarm"]), ("ignored", want_reason, False))
            self.assertEqual(client.calls, [])
            self.assertEqual(alarms, [])
            self.assertEqual(len(logs), 1)

    def test_forecast_alone_does_nothing_but_positive_actual_still_acts(self) -> None:
        for ev in (make_event(cost=0.0, forecast=1.0), make_event(include_cost=False, forecast=1.0)):
            res, _, alarms, _, client = self.run_case(ev, cfg=dict(BASE_CFG, armed=True))
            self.assertEqual((res["action"], res["reason"], res["alarm"]), ("ignored", "forecast_only", False))
            self.assertEqual(client.calls, [])
            self.assertEqual(alarms, [])
        res, _, alarms, _, client = self.run_case(
            make_event(cost=0.01, forecast=1.0), cfg=dict(BASE_CFG, armed=True),
        )
        self.assertEqual(res["action"], "unlinked")
        self.assertEqual(len(alarms), 1)
        self.assertEqual([p for op, p in client.calls if op == "disable"], [CI_ONE, CI_TWO])

    def test_positive_disarmed_default_decides_logs_alarms_without_update(self) -> None:
        parsed_cfg, err = unlink.parse_config(BASE_CFG)
        self.assertIsNone(err)
        assert parsed_cfg is not None
        self.assertFalse(parsed_cfg["armed"])
        res, logs, alarms, _, client = self.run_case(make_event(cost=0.01))
        self.assertEqual(res["action"], "would_unlink")
        self.assertFalse(res["armed"])
        self.assertTrue(res["alarm"])
        self.assertEqual(res["severity"], "WARNING")
        self.assertEqual(res["would_unlink"], [CI_ONE, CI_TWO])
        self.assertEqual(len(logs), 1)
        self.assertEqual(len(alarms), 1)
        self.assertEqual(client.calls, [("get", CI_ONE), ("project", CI_ONE), ("get", CI_TWO), ("project", CI_TWO)])

    def test_positive_armed_unlinks_and_verifies_resulting_state(self) -> None:
        ev = make_event(cost=0.01, publish_time="2026-12-16T12:00:00.123456789Z")
        res, _, alarms, _, client = self.run_case(ev, cfg=dict(BASE_CFG, armed=True))
        self.assertEqual(res["action"], "unlinked")
        self.assertEqual(res["severity"], "CRITICAL")
        self.assertEqual(res["unlinked"], [CI_ONE, CI_TWO])
        self.assertEqual(res["already_unlinked"], [])
        self.assertFalse(res["retryable"])
        self.assertEqual(len(alarms), 1)
        self.assertEqual(client.links, {CI_ONE: None, CI_TWO: None})
        # Inspect both -> disable 1 -> verify 1 -> disable 2 -> verify 2
        self.assertEqual(client.calls, [
            ("get", CI_ONE), ("project", CI_ONE), ("get", CI_TWO), ("project", CI_TWO),
            ("disable", CI_ONE), ("get", CI_ONE),
            ("disable", CI_TWO), ("get", CI_TWO),
        ])

    def test_wrong_source_auth_and_malformed_inputs_rejected(self) -> None:
        cases = [
            ("unauthenticated", make_event(), False, "unauthenticated"),
            ("wrong account A", make_event(account=ACCT_A), True, "wrong_billing_account"),
            ("malformed account", make_event(account={}), True, "wrong_billing_account"),
            ("wrong budget", make_event(budget_id="other-budget"), True, "wrong_budget_id"),
            ("wrong topic", make_event(source=f"//pubsub.googleapis.com/projects/{HOST_PROJ}/topics/other"), True, "wrong_source"),
            ("wrong sub", make_event(subscription=f"projects/{HOST_PROJ}/subscriptions/other"), True, "wrong_subscription"),
            ("wrong schema", make_event(schema="2.0"), True, "unsupported_schema_version"),
            ("wrong currency", make_event(currency="EUR"), True, "wrong_currency"),
            ("wrong event type", make_event(event_type="google.cloud.audit.log.v1.written"), True, "wrong_event_type"),
            ("wrong display name", make_event(display_name="other"), True, "wrong_budget_display_name"),
            ("bad base64", make_event(raw_data="!!!not-base64!!!"), True, "invalid_payload_json"),
            ("non-finite JSON", make_event(raw_data=base64.b64encode(b'{"costAmount":NaN,"currencyCode":"USD","costIntervalStart":"2026-12-01T00:00:00Z"}').decode()), True, "invalid_payload_json"),
            ("bool cost", make_event(cost=True), True, "invalid_cost_amount"),
            ("string cost", make_event(cost="0.01"), True, "invalid_cost_amount"),
            ("missing cost no forecast", make_event(include_cost=False), True, "missing_cost_amount"),
        ]
        for label, ev, authed, want_reason in cases:
            with self.subTest(label=label):
                res, _, alarms, _, client = self.run_case(ev, cfg=dict(BASE_CFG, armed=True), authenticated=authed)
                self.assertEqual((res["action"], res["reason"], res["alarm"]), ("rejected", want_reason, True))
                self.assertEqual(client.calls, [])
                self.assertEqual(len(alarms), 1)

    def test_mixed_scope_config_and_runtime_refused(self) -> None:
        bad_cfgs = [
            ("one target", dict(BASE_CFG, target_projects=[CI_ONE])),
            ("three targets", dict(BASE_CFG, target_projects=[CI_ONE, CI_TWO, "example-ci-three"])),
            ("duplicate targets", dict(BASE_CFG, target_projects=[CI_ONE, CI_ONE])),
            ("yard in targets", dict(BASE_CFG, target_projects=[CI_ONE, YARD])),
            ("shared host project", dict(BASE_CFG, target_projects=[CI_ONE, HOST_PROJ])),
            ("mixed account_scope", dict(BASE_CFG, account_scope="mixed")),
            ("unknown key", dict(BASE_CFG, extra_flag=True)),
            ("forged validated marker", dict(BASE_CFG, _validated=True)),
            ("string armed", dict(BASE_CFG, armed="true")),
            ("null labels", dict(BASE_CFG, required_labels=None)),
            ("empty labels", dict(BASE_CFG, required_labels={})),
            ("newline duplicate target", dict(BASE_CFG, target_projects=[CI_ONE, CI_ONE + "\n"])),
            ("newline yard target", dict(BASE_CFG, target_projects=[CI_ONE, YARD + "\n"])),
            ("newline host target", dict(BASE_CFG, target_projects=[CI_ONE, HOST_PROJ + "\n"])),
            ("newline account id", dict(BASE_CFG, billing_account_id=ACCT_B + "\n")),
            ("newline subscription", dict(BASE_CFG, expected_subscription=SUB + "\n")),
            ("ignored overlaps B", dict(BASE_CFG, ignored_billing_accounts=[ACCT_B])),
            ("overflow not_before", dict(BASE_CFG, not_before="9999-12-31T23:59:59-10:00")),
        ]
        for label, cfg in bad_cfgs:
            with self.subTest(config=label):
                res, _, alarms, _, client = self.run_case(make_event(), cfg=cfg)
                self.assertEqual((res["action"], res["reason"], res["alarm"]), ("rejected", "invalid_config", True))
                self.assertEqual(client.calls, [])
                self.assertEqual(len(alarms), 1)

        # Runtime: second project moved to account A -> refuse BOTH, zero disable calls
        moved = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_A})
        res, _, alarms, _, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=moved)
        self.assertEqual((res["action"], res["reason"], res["alarm"]), ("rejected", "mixed_or_changed_billing", True))
        self.assertEqual(moved.calls, [("get", CI_ONE), ("project", CI_ONE), ("get", CI_TWO)])
        self.assertEqual(moved.links[CI_ONE], ACCT_B)
        self.assertEqual(len(alarms), 1)

        # Runtime: inconsistent state (enabled True, empty account) -> refused
        inconsistent = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        inconsistent.get_script[CI_TWO] = [{"projectId": CI_TWO, "billingAccountName": "", "billingEnabled": True}]
        res, _, _, _, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=inconsistent)
        self.assertEqual((res["action"], res["reason"]), ("rejected", "inconsistent_billing_state"))
        self.assertFalse(any(op == "disable" for op, _ in inconsistent.calls))

        # Runtime: required_labels rejects yard/shared/missing label
        labeled = StubBillingClient(
            {CI_ONE: ACCT_B, CI_TWO: ACCT_B},
            labels={CI_ONE: {"spend-guard-role": "ci-only"}, CI_TWO: {"spend-guard-role": "yard"}},
        )
        cfg_lbl = dict(BASE_CFG, armed=True, required_labels={"spend-guard-role": "ci-only"})
        res, _, alarms, _, _ = self.run_case(make_event(), cfg=cfg_lbl, client=labeled)
        self.assertEqual((res["action"], res["reason"], res["alarm"]), ("rejected", "mixed_or_forbidden_scope", True))
        self.assertFalse(any(op == "disable" for op, _ in labeled.calls))
        self.assertEqual(len(alarms), 1)

    def test_default_policy_checks_ci_scope_before_any_write(self) -> None:
        for labels in ({}, {"spend-guard-role": "yard"}, {"spend-guard-role": "shared"},
                       {"spend-guard-role": "mixed"}, {"spend-guard-role": "ci-only", "scope": "shared"}):
            with self.subTest(labels=labels):
                client = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B}, labels={
                    CI_ONE: {"spend-guard-role": "ci-only"}, CI_TWO: labels,
                })
                res, _, alarms, _, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=client)
                self.assertEqual((res["action"], res["reason"]), ("rejected", "mixed_or_forbidden_scope"))
                self.assertTrue(alarms)
                self.assertFalse(any(op == "disable" for op, _ in client.calls))
                self.assertEqual(client.links, {CI_ONE: ACCT_B, CI_TWO: ACCT_B})

    def test_large_finite_cost_still_trips(self) -> None:
        res, _, alarms, _, client = self.run_case(make_event(cost=10 ** 400), cfg=dict(BASE_CFG, armed=True))
        self.assertEqual(res["action"], "unlinked")
        self.assertTrue(alarms)
        self.assertEqual(client.links, {CI_ONE: None, CI_TWO: None})

    def test_scope_read_failures_alarm_and_retry_before_writes(self) -> None:
        for status, transient, action in ((403, False, "access_refused"), (503, True, "unresolved")):
            with self.subTest(status=status):
                client = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
                with mock.patch.object(client, "get_project", side_effect=unlink.BillingError(
                        f"HTTP {status}", status=status, transient=transient)) as read:
                    res, _, alarms, sleeps, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=client)
                self.assertEqual((res["action"], res["reason"], res["retryable"]), (action, "project_read_failed", transient))
                self.assertEqual(read.call_count, 3 if transient else 1)
                self.assertEqual(sleeps, [0.5, 1.0] if transient else [])
                self.assertTrue(alarms)
                self.assertFalse(any(op == "disable" for op, _ in client.calls))

    def test_replay_duplicate_cold_start_and_stale_not_before(self) -> None:
        seen: OrderedDict = OrderedDict()
        client = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        ev = make_event(message_id="msg-dup-1")
        r1, _, _, _, _ = self.run_case(ev, cfg=dict(BASE_CFG, armed=True), client=client, seen=seen)
        self.assertEqual(r1["action"], "unlinked")
        calls_before = len(client.calls)
        r2, _, alarms, _, _ = self.run_case(ev, cfg=dict(BASE_CFG, armed=True), client=client, seen=seen)
        self.assertEqual((r2["action"], r2["reason"], r2["alarm"]), ("replayed", "duplicate_message_id", False))
        self.assertEqual(len(client.calls), calls_before)
        self.assertEqual(alarms, [])

        # Cold-start replay (empty seen) after unlink -> already_unlinked, zero disable calls
        r3, _, alarms3, _, _ = self.run_case(ev, cfg=dict(BASE_CFG, armed=True), client=client, seen=OrderedDict())
        self.assertEqual((r3["action"], r3["alarm"]), ("already_unlinked", False))
        self.assertEqual(alarms3, [])
        self.assertEqual(sum(1 for op, _ in client.calls if op == "disable"), 2)

        # Pre-recovery stale delivery after relink + re-arm with not_before -> refused & alarmed
        relinked = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        cfg_nb = dict(BASE_CFG, armed=True, not_before="2026-12-16T13:00:00Z")
        stale_ev = make_event(message_id="msg-old", publish_time="2026-12-16T12:59:59Z")
        r4, _, alarms4, _, _ = self.run_case(stale_ev, cfg=cfg_nb, client=relinked)
        self.assertEqual((r4["action"], r4["reason"], r4["alarm"]), ("stale_replay", "publish_time_before_not_before", True))
        self.assertEqual(relinked.calls, [])
        self.assertEqual(len(alarms4), 1)

    def test_older_period_notice_after_rearm_refused_by_min_interval_start(self) -> None:
        # Re-armed on December's zero notice; a November notice delivered late (publish time past not_before)
        cfg = dict(BASE_CFG, armed=True, not_before="2026-11-30T20:00:00Z", min_interval_start="2026-12-01T08:00:00Z")
        late = make_event(message_id="msg-nov", cost=4.20, publish_time="2026-12-01T03:00:00Z",
                          interval_start="2026-11-01T07:00:00Z")
        res, _, alarms, _, client = self.run_case(late, cfg=cfg)
        self.assertEqual((res["action"], res["reason"], res["alarm"]),
                         ("stale_period", "cost_interval_before_min_interval_start", True))
        self.assertEqual((res["cost_interval_start"], res["min_interval_start"], res["publish_time"]),
                         ("2026-11-01T07:00:00Z", "2026-12-01T08:00:00Z", "2026-12-01T03:00:00Z"))
        self.assertEqual((client.calls, len(alarms)), ([], 1))
        # Without the floor the same delivery unlinks: the floor is what stops it
        res_nf, _, _, _, client_nf = self.run_case(late, cfg=dict(cfg, min_interval_start=None))
        self.assertEqual(res_nf["action"], "unlinked")
        self.assertEqual(sum(1 for op, _ in client_nf.calls if op == "disable"), 2)
        # The re-armed period's own positive notice still acts
        fresh = make_event(message_id="msg-dec", cost=0.02, publish_time="2026-12-02T09:00:00Z")
        res_dec, _, _, _, _ = self.run_case(fresh, cfg=cfg)
        self.assertEqual(res_dec["action"], "unlinked")
        # The re-arm copies the zero notice's logged publish_time and cost_interval_start (runbook step 7),
        # and with both a same-period positive notice published before the zero one is refused too
        zero = make_event(message_id="msg-zero", cost=0, publish_time="2026-12-20T10:00:00Z",
                          interval_start="2026-12-01T08:00:00Z")
        res_z, logs_z, _, _, _ = self.run_case(zero, cfg=dict(BASE_CFG))
        self.assertEqual((res_z["action"], res_z["reason"]), ("ignored", "zero_cost"))
        rearm = dict(BASE_CFG, armed=True, not_before=logs_z[0]["publish_time"],
                     min_interval_start=logs_z[0]["cost_interval_start"])
        same_period = make_event(message_id="msg-dec-early", cost=4.2, publish_time="2026-12-19T09:00:00Z")
        res_sp, _, _, _, client_sp = self.run_case(same_period, cfg=rearm)
        self.assertEqual(res_sp["action"], "stale_replay")
        self.assertEqual(client_sp.calls, [])
        for bad in ("2026-12-01", "not a time", 7):
            cfg_bad, err = unlink.parse_config(dict(BASE_CFG, min_interval_start=bad))
            self.assertIsNone(cfg_bad)
            self.assertIn("min_interval_start", err or "")

    def test_already_unlinked_full_and_single_target(self) -> None:
        # Both already detached (using real proto3 omitted false/empty fields on CI_ONE)
        both_off = StubBillingClient({CI_ONE: None, CI_TWO: None})
        both_off.omitted_proto3.add(CI_ONE)
        res, _, alarms, _, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=both_off)
        self.assertEqual((res["action"], res["alarm"], res["already_unlinked"]), ("already_unlinked", False, [CI_ONE, CI_TWO]))
        self.assertEqual(both_off.calls, [("get", CI_ONE), ("project", CI_ONE), ("get", CI_TWO), ("project", CI_TWO)])
        self.assertEqual(alarms, [])

        # One detached, one still linked -> only linked target disabled
        one_off = StubBillingClient({CI_ONE: None, CI_TWO: ACCT_B})
        res2, _, alarms2, _, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=one_off)
        self.assertEqual(res2["action"], "unlinked")
        self.assertEqual(res2["already_unlinked"], [CI_ONE])
        self.assertEqual(res2["unlinked"], [CI_TWO])
        self.assertEqual(len(alarms2), 1)
        self.assertEqual([p for op, p in one_off.calls if op == "disable"], [CI_TWO])

    def test_partial_success_and_pubsub_redelivery_completes(self) -> None:
        seen: OrderedDict = OrderedDict()
        client = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        err503 = unlink.BillingError("HTTP 503", status=503, transient=True)
        client.disable_script[CI_TWO] = [err503, err503, err503]
        ev = make_event(message_id="msg-partial")
        res, _, alarms, sleeps, _ = self.run_case(ev, cfg=dict(BASE_CFG, armed=True), client=client, seen=seen)
        self.assertEqual(res["action"], "partial")
        self.assertEqual(res["unlinked"], [CI_ONE])
        self.assertIn(CI_TWO, res["failed"])
        self.assertTrue(res["alarm"])
        self.assertTrue(res["retryable"])
        self.assertEqual(len(alarms), 1)
        self.assertEqual(sleeps, [0.5, 1.0])
        self.assertEqual(len(seen), 0)  # must NOT mark incomplete message as seen

        # Pub/Sub retries same message_id -> CI_ONE already detached, CI_TWO now succeeds
        res2, _, alarms2, _, _ = self.run_case(ev, cfg=dict(BASE_CFG, armed=True), client=client, seen=seen)
        self.assertEqual(res2["action"], "unlinked")
        self.assertEqual(res2["already_unlinked"], [CI_ONE])
        self.assertEqual(res2["unlinked"], [CI_TWO])
        self.assertFalse(res2["retryable"])
        self.assertEqual(len(alarms2), 1)
        self.assertEqual(len(seen), 1)

        # Post-unlink verification still showing billing attached -> partial & retryable
        stuck = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        stuck.keep_attached.add(CI_TWO)
        res3, _, _, _, _ = self.run_case(make_event(message_id="msg-stuck"), cfg=dict(BASE_CFG, armed=True), client=stuck)
        self.assertEqual(res3["action"], "partial")
        self.assertEqual(res3["failed"][CI_TWO]["reason"], "unlink_unverified")
        self.assertTrue(res3["retryable"])

    def test_access_refusal_never_retries_and_alarms(self) -> None:
        # 403 on read -> stops before any disable call, zero sleeps
        read_403 = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        read_403.get_script[CI_ONE] = [unlink.BillingError("HTTP 403", status=403, transient=False)]
        res, _, alarms, sleeps, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=read_403)
        self.assertEqual((res["action"], res["retryable"], res["alarm"]), ("access_refused", False, True))
        self.assertEqual(read_403.calls, [("get", CI_ONE)])
        self.assertEqual(sleeps, [])
        self.assertEqual(len(alarms), 1)

        # 403 on disable -> zero retries, alarm, not retryable
        dis_403 = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        dis_403.disable_script[CI_ONE] = [unlink.BillingError("HTTP 403", status=403, transient=False)]
        dis_403.disable_script[CI_TWO] = [unlink.BillingError("HTTP 403", status=403, transient=False)]
        res2, _, alarms2, sleeps2, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=dis_403)
        self.assertEqual((res2["action"], res2["retryable"], res2["alarm"]), ("access_refused", False, True))
        self.assertEqual(sleeps2, [])
        self.assertEqual(len(alarms2), 1)

    def test_transient_retries_succeed_on_read_disable_and_verify(self) -> None:
        client = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
        t503 = unlink.BillingError("HTTP 503", status=503, transient=True)
        t429 = unlink.BillingError("HTTP 429", status=429, transient=True)
        client.get_script[CI_ONE] = [t503]  # inspect retry
        client.disable_script[CI_ONE] = [t429]  # disable retry
        client.get_script[CI_TWO] = [
            {"projectId": CI_TWO, "billingAccountName": f"billingAccounts/{ACCT_B}", "billingEnabled": True},
            t503,  # verify retry after disable
        ]
        res, _, alarms, sleeps, _ = self.run_case(make_event(), cfg=dict(BASE_CFG, armed=True), client=client)
        self.assertEqual(res["action"], "unlinked")
        self.assertEqual(res["unlinked"], [CI_ONE, CI_TWO])
        self.assertFalse(res["retryable"])
        self.assertEqual(sleeps, [0.5, 0.5, 0.5])
        self.assertEqual(len(alarms), 1)

    def test_billing_api_client_rest_contract_and_entrypoint(self) -> None:
        seen_reqs: list[tuple[str, str, bytes | None, str | None]] = []

        class FakeResp:
            def __init__(self, body: bytes) -> None:
                self._body = body

            def read(self) -> bytes:
                return self._body

            def __enter__(self) -> FakeResp:
                return self

            def __exit__(self, *args: object) -> bool:
                return False

        class FakeOpener:
            def __init__(self, responses: list[object]) -> None:
                self._responses = list(responses)

            def open(self, req: object, timeout: float = 0) -> FakeResp:
                seen_reqs.append((req.get_method(), req.full_url, req.data, req.get_header("Authorization")))
                self_timeout = timeout
                assert self_timeout == 15.0
                nxt = self._responses.pop(0)
                if isinstance(nxt, BaseException):
                    raise nxt
                assert isinstance(nxt, bytes)
                return FakeResp(nxt)

        opener = FakeOpener([
            json.dumps({"projectId": CI_ONE, "billingEnabled": True, "billingAccountName": f"billingAccounts/{ACCT_B}"}).encode(),
            json.dumps({"projectId": CI_ONE, "billingEnabled": False, "billingAccountName": ""}).encode(),
            urllib.error.HTTPError("https://example.invalid", 503, "unavailable", {}, io.BytesIO(b"")),
            urllib.error.HTTPError("https://example.invalid", 403, "forbidden", {}, io.BytesIO(b"")),
        ])
        api = unlink.BillingApiClient(token_provider=lambda: "stub", opener=opener)
        self.assertTrue(api.get_billing_info(CI_ONE)["billingEnabled"])
        self.assertFalse(api.disable_billing(CI_ONE)["billingEnabled"])
        self.assertEqual(seen_reqs[0], ("GET", f"{unlink.BILLING_BASE}/{CI_ONE}/billingInfo", None, "Bearer stub"))
        self.assertEqual(seen_reqs[1], ("PUT", f"{unlink.BILLING_BASE}/{CI_ONE}/billingInfo", b'{"billingAccountName": ""}', "Bearer stub"))
        with self.assertRaises(unlink.BillingError) as e503:
            api.get_billing_info(CI_ONE)
        self.assertTrue(e503.exception.transient and e503.exception.status == 503)
        with self.assertRaises(unlink.BillingError) as e403:
            api.disable_billing(CI_ONE)
        self.assertTrue((not e403.exception.transient) and e403.exception.status == 403)
        with self.assertRaises(unlink.BillingError):
            api.disable_billing("../bad")
        with self.assertRaises(unlink.BillingError):
            api.get_billing_info(CI_ONE + "\n")

        # load_config from file + handle_budget_event CloudEvent raises on transient failure
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "cfg.json"
            cfg_path.write_text(json.dumps(dict(BASE_CFG, armed=True, max_retries=0)), encoding="utf-8")
            loaded, err = unlink.load_config({"UNLINK_CONFIG_FILE": str(cfg_path)})
            self.assertIsNone(err)
            assert loaded is not None
            self.assertTrue(loaded["armed"])

            failing = StubBillingClient({CI_ONE: ACCT_B, CI_TWO: ACCT_B})
            failing.get_script[CI_ONE] = [unlink.BillingError("HTTP 503", status=503, transient=True)]
            unlink._SEEN.clear()
            with mock.patch.dict(os.environ, {"UNLINK_CONFIG_FILE": str(cfg_path)}, clear=False), \
                    mock.patch.object(unlink, "BillingApiClient", return_value=failing), \
                    mock.patch("sys.stderr", new_callable=io.StringIO):
                with self.assertRaises(unlink.TransientUnlinkError):
                    unlink.handle_budget_event(FakeCloudEvent(make_event(message_id="ce-retry")))

            # A failed read of the mounted secret raises so Pub/Sub redelivers; a malformed file does not
            missing = str(Path(tmp) / "absent.json")
            _, err_io = unlink.load_config({"UNLINK_CONFIG_FILE": missing})
            self.assertTrue((err_io or "").startswith(unlink.CONFIG_READ_FAILED))
            with mock.patch.dict(os.environ, {"UNLINK_CONFIG_FILE": missing}, clear=False), \
                    mock.patch("sys.stderr", new_callable=io.StringIO) as err_out:
                with self.assertRaises(unlink.TransientUnlinkError):
                    unlink.handle_budget_event(FakeCloudEvent(make_event(message_id="ce-cfg-io")))
            rec = json.loads(err_out.getvalue().strip().splitlines()[-1])
            self.assertEqual((rec["reason"], rec["retryable"], rec["alarm"]), ("invalid_config", True, True))
            bad_path = Path(tmp) / "bad.json"
            bad_path.write_text("{not json", encoding="utf-8")
            with mock.patch.dict(os.environ, {"UNLINK_CONFIG_FILE": str(bad_path)}, clear=False), \
                    mock.patch("sys.stderr", new_callable=io.StringIO):
                rec_bad = unlink.handle_budget_event(FakeCloudEvent(make_event(message_id="ce-cfg-bad")))
            self.assertEqual((rec_bad["reason"], rec_bad["retryable"], rec_bad["alarm"]), ("invalid_config", False, True))

    def test_ignored_billing_accounts_and_extreme_timestamps(self) -> None:
        cfg_shared = dict(BASE_CFG, armed=True, ignored_billing_accounts=[ACCT_A])
        res, logs, alarms, _, client = self.run_case(make_event(account=ACCT_A), cfg=cfg_shared)
        self.assertEqual((res["action"], res["reason"], res["severity"], res["alarm"]),
                         ("ignored", "ignored_billing_account", "INFO", False))
        self.assertEqual((client.calls, alarms, len(logs)), ([], [], 1))

        # Account A on a wrong topic still rejects with alarm
        bad_src = make_event(account=ACCT_A, source=f"//pubsub.googleapis.com/projects/{HOST_PROJ}/topics/wrong")
        res_src, _, alarms_src, _, _ = self.run_case(bad_src, cfg=cfg_shared)
        self.assertEqual((res_src["action"], res_src["reason"], res_src["alarm"]), ("rejected", "wrong_source", True))
        self.assertEqual(len(alarms_src), 1)

        # Unlisted account C still rejects with alarm
        res_c, _, alarms_c, _, _ = self.run_case(make_event(account="000000-555555-666666"), cfg=cfg_shared)
        self.assertEqual((res_c["action"], res_c["reason"], res_c["alarm"]), ("rejected", "wrong_billing_account", True))
        self.assertEqual(len(alarms_c), 1)

        # Overflow RFC3339 timestamps in publishTime and costIntervalStart return rejected, never OverflowError
        for ev, want in (
            (make_event(publish_time="9999-12-31T23:59:59-10:00"), "invalid_publish_time"),
            (make_event(interval_start="0001-01-01T00:00:00+10:00"), "invalid_cost_interval_start"),
        ):
            r_ov, _, alarms_ov, _, _ = self.run_case(ev, cfg=dict(BASE_CFG, armed=True))
            self.assertEqual((r_ov["action"], r_ov["reason"], r_ov["alarm"]), ("rejected", want, True))
            self.assertEqual(len(alarms_ov), 1)

    def test_bearer_scopes_auth_errors_and_http_wire_exceptions(self) -> None:
        # 1. token_provider network error is translated into transient BillingError -> retried, logged, alarmed
        def fail_fn() -> str:
            raise ConnectionError("metadata timeout")

        logs: list[dict] = []
        alarms: list[dict] = []
        sleeps: list[float] = []
        api_conn = unlink.BillingApiClient(token_provider=fail_fn)
        res = unlink.handle_notification(
            make_event(), dict(BASE_CFG, armed=True, max_retries=1), api_conn,
            log_fn=logs.append, alarm_fn=alarms.append, sleep=sleeps.append,
        )
        self.assertEqual((res["action"], res["retryable"], res["alarm"]), ("unresolved", True, True))
        self.assertEqual((len(logs), len(alarms), sleeps), (1, 1, [0.5]))

        # 2. http.client.IncompleteRead and BadStatusLine caught as transient BillingError
        class WireFailOpener:
            def __init__(self, exc: BaseException) -> None:
                self._exc = exc

            def open(self, req: object, timeout: float = 0) -> object:
                raise self._exc

        for exc in (http.client.IncompleteRead(b"partial"), http.client.BadStatusLine("bad")):
            logs_w, alarms_w, sleeps_w = [], [], []
            api_w = unlink.BillingApiClient(token_provider=lambda: "stub", opener=WireFailOpener(exc))
            res_w = unlink.handle_notification(
                make_event(), dict(BASE_CFG, armed=True, max_retries=1), api_w,
                log_fn=logs_w.append, alarm_fn=alarms_w.append, sleep=sleeps_w.append,
            )
            self.assertEqual((res_w["action"], res_w["retryable"], res_w["alarm"]), ("unresolved", True, True))
            self.assertEqual((len(logs_w), len(alarms_w), sleeps_w), (1, 1, [0.5]))

        # 3. ADC scopes: billing calls use BILLING_SCOPE, get_project uses CRM_SCOPE; auth errors classified properly
        class FakeGoogleAuthError(Exception):
            pass

        class FakeTransportError(FakeGoogleAuthError):
            pass

        class FakeDefaultCredsError(FakeGoogleAuthError):
            pass

        class FakeRefreshError(FakeGoogleAuthError):
            def __init__(self, msg: str, *, retryable: bool = False) -> None:
                super().__init__(msg)
                self.retryable = retryable

        class FakeRequestException(Exception):
            pass

        seen_scopes: list[list[str]] = []
        seen_urls: list[str] = []
        adc_action: list[object] = ["ok"]

        class FakeCreds:
            def __init__(self) -> None:
                self.valid = False
                self.token = "adc"

            def refresh(self, _req: object) -> None:
                act = adc_action[0]
                if isinstance(act, BaseException):
                    raise act
                self.valid = True

        def fake_default(scopes: list[str] | None = None) -> tuple[FakeCreds, str]:
            seen_scopes.append(list(scopes or []))
            if isinstance(adc_action[0], FakeDefaultCredsError):
                raise adc_action[0]
            return FakeCreds(), HOST_PROJ

        class JsonOpener:
            def open(self, req: object, timeout: float = 0) -> object:
                seen_urls.append(req.full_url)
                body = json.dumps({"projectId": CI_ONE, "labels": {"spend-guard-role": "ci-only"}}).encode()
                return type("R", (), {"read": lambda self: body, "__enter__": lambda self: self, "__exit__": lambda self, *a: False})()

        ga = types.ModuleType("google.auth")
        ga.default = fake_default  # type: ignore[attr-defined]
        ga_exc = types.ModuleType("google.auth.exceptions")
        ga_exc.GoogleAuthError = FakeGoogleAuthError  # type: ignore[attr-defined]
        ga_exc.TransportError = FakeTransportError  # type: ignore[attr-defined]
        ga_exc.DefaultCredentialsError = FakeDefaultCredsError  # type: ignore[attr-defined]
        ga_exc.RefreshError = FakeRefreshError  # type: ignore[attr-defined]
        ga.exceptions = ga_exc  # type: ignore[attr-defined]
        ga_tr = types.ModuleType("google.auth.transport")
        ga_tr_req = types.ModuleType("google.auth.transport.requests")
        ga_tr_req.Request = lambda: object()  # type: ignore[attr-defined]
        ga_tr.requests = ga_tr_req  # type: ignore[attr-defined]
        ga.transport = ga_tr  # type: ignore[attr-defined]
        req_mod = types.ModuleType("requests")
        req_exc = types.ModuleType("requests.exceptions")
        req_exc.RequestException = FakeRequestException  # type: ignore[attr-defined]
        req_mod.exceptions = req_exc  # type: ignore[attr-defined]
        google_pkg = types.ModuleType("google")
        google_pkg.auth = ga  # type: ignore[attr-defined]
        fake_mods = {
            "google": google_pkg, "google.auth": ga, "google.auth.exceptions": ga_exc,
            "google.auth.transport": ga_tr, "google.auth.transport.requests": ga_tr_req,
            "requests": req_mod, "requests.exceptions": req_exc,
        }
        def fresh_adc() -> None:
            unlink._ADC_CREDS.clear()

        self.addCleanup(fresh_adc)
        # The host may export either variable; the cases below set each one themselves.
        env_no_run = {k: v for k, v in os.environ.items() if k not in ("K_SERVICE", "GOOGLE_APPLICATION_CREDENTIALS")}
        with mock.patch.dict(sys.modules, fake_mods), mock.patch.dict(os.environ, env_no_run, clear=True):
            fresh_adc()
            adc_client = unlink.BillingApiClient(opener=JsonOpener())
            adc_client.get_billing_info(CI_ONE)
            meta = adc_client.get_project(CI_ONE)
            self.assertEqual(meta["labels"]["spend-guard-role"], "ci-only")
            self.assertEqual(seen_scopes, [[unlink.BILLING_SCOPE], [unlink.CRM_SCOPE]])
            self.assertEqual(seen_urls[1], f"{unlink.CRM_BASE}/{CI_ONE}")
            # Discovery runs once per scope per process, across calls and clients
            unlink.BillingApiClient(opener=JsonOpener()).get_billing_info(CI_TWO)
            self.assertEqual(seen_scopes, [[unlink.BILLING_SCOPE], [unlink.CRM_SCOPE]])

            # A stale cached credential is refreshed, and a refresh failure is classified
            unlink._ADC_CREDS[unlink.BILLING_SCOPE].valid = False
            adc_action[0] = FakeTransportError("timeout")
            with self.assertRaises(unlink.BillingError) as e_tr:
                adc_client.get_billing_info(CI_ONE)
            self.assertTrue(e_tr.exception.transient)

            adc_action[0] = FakeDefaultCredsError("no adc")
            fresh_adc()
            with self.assertRaises(unlink.BillingError) as e_def:
                adc_client.get_billing_info(CI_ONE)
            self.assertTrue((not e_def.exception.transient) and e_def.exception.status == 401)
            # On Cloud Run a metadata server always exists: failing to find credentials is a blip, retried
            with mock.patch.dict(os.environ, {"K_SERVICE": "spend-guard-unlink"}):
                with self.assertRaises(unlink.BillingError) as e_def_run:
                    adc_client.get_billing_info(CI_ONE)
            self.assertTrue(e_def_run.exception.transient and e_def_run.exception.status is None)
            # A credentials file named by GOOGLE_APPLICATION_CREDENTIALS fails the same way: setup, never retried
            with mock.patch.dict(os.environ, {"K_SERVICE": "spend-guard-unlink", "GOOGLE_APPLICATION_CREDENTIALS": "/x.json"}):
                with self.assertRaises(unlink.BillingError) as e_def_file:
                    adc_client.get_billing_info(CI_ONE)
            self.assertTrue((not e_def_file.exception.transient) and e_def_file.exception.status == 401)
            self.assertNotIn(unlink.BILLING_SCOPE, unlink._ADC_CREDS)

            adc_action[0] = FakeRefreshError("revoked", retryable=False)
            with self.assertRaises(unlink.BillingError) as e_ref_perm:
                adc_client.get_billing_info(CI_ONE)
            self.assertTrue((not e_ref_perm.exception.transient) and e_ref_perm.exception.status == 401)

            adc_action[0] = FakeRefreshError("503", retryable=True)
            with self.assertRaises(unlink.BillingError) as e_ref_tr:
                adc_client.get_billing_info(CI_ONE)
            self.assertTrue(e_ref_tr.exception.transient)

            # google-auth's metadata road wraps a TransportError in a RefreshError left retryable=False
            wrapped = FakeRefreshError("metadata unreachable", retryable=False)
            wrapped.__cause__ = FakeTransportError("timed out")
            adc_action[0] = wrapped
            with self.assertRaises(unlink.BillingError) as e_ref_wrap:
                adc_client.get_billing_info(CI_ONE)
            self.assertTrue(e_ref_wrap.exception.transient)

    def test_retry_budget_fits_the_function_timeout(self) -> None:
        cfg, err = unlink.parse_config(dict(BASE_CFG, max_retries=3, retry_delay_s=10))
        self.assertIsNone(cfg)
        self.assertIn("worst case", err or "")
        for bad in ({"max_retries": 4}, {"retry_delay_s": 10 ** 400}, {"retry_delay_s": float("nan")}):
            cfg, err = unlink.parse_config(dict(BASE_CFG, **bad))
            self.assertIsNone(cfg, bad)
            self.assertIn("required", err or "", bad)
        cfg, err = unlink.parse_config(dict(BASE_CFG, max_retries=2, retry_delay_s=0.5))
        self.assertIsNone(err)
        worst = (cfg["max_retries"] + 1) * unlink.CALL_TIMEOUT_S + cfg["retry_delay_s"] * (2 ** cfg["max_retries"] - 1)
        self.assertLess(8 * worst, 540)

    def test_iam_role_yaml_is_strictly_project_scoped(self) -> None:
        role_text = (MOD_DIR / "iam-role.yaml").read_text(encoding="utf-8")
        perms = [line.strip()[2:].strip() for line in role_text.splitlines() if line.strip().startswith("- ")]
        self.assertEqual(perms, [
            "resourcemanager.projects.get",
            "resourcemanager.projects.deleteBillingAssignment",
        ])


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Cloud Run function that unlinks billing from B's two CI-only projects on positive net spend.

Default disarmed (`armed: false`): decides targets, logs structured JSON and alarms without
calling `projects.updateBillingInfo`. Private configuration arrives via `UNLINK_CONFIG_FILE`
or `UNLINK_CONFIG_JSON`; no project IDs or billing IDs live in this repository.
"""
from __future__ import annotations

import base64
import binascii
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import http.client
import json
import math
import os
import re
import sys
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request

try:
    import functions_framework
except ImportError:  # local suites run on stdlib only
    functions_framework = None

EVENT_TYPE = "google.cloud.pubsub.topic.v1.messagePublished"
SCHEMA_VERSION = "1.0"
BILLING_BASE = "https://cloudbilling.googleapis.com/v1/projects"
CRM_BASE = "https://cloudresourcemanager.googleapis.com/v3/projects"
BILLING_SCOPE = "https://www.googleapis.com/auth/cloud-billing"
CRM_SCOPE = "https://www.googleapis.com/auth/cloud-platform.read-only"
TRANSIENT_HTTP = frozenset({408, 429, 500, 502, 503, 504})
FORBIDDEN_SCOPES = frozenset({"yard", "shared", "mixed"})
SEEN_CAP = 2048
# One API call's HTTP retry budget (each attempt's HTTP timeout plus the backoff between them) stays
# under CALL_BUDGET_S, so in the usual case an armed run's eight calls (two targets × billing read,
# labels, disable, verify) fit the deployed 540 s timeout. It is a budget, not a hard limit: the
# timeout bounds each socket wait (connect, each read), not a whole attempt, and DNS lookup has no
# bound, so a slow but live call can run longer. Credential discovery and token refresh are not
# counted either; a run the platform kills is redelivered and caught by the README's error alert
# policy.
CALL_TIMEOUT_S = 15.0
CALL_BUDGET_S = 60.0

ACCOUNT_RE = re.compile(r"\A[A-F0-9]{6}-[A-F0-9]{6}-[A-F0-9]{6}\Z")
BUDGET_RE = re.compile(r"\A[A-Za-z0-9._-]+\Z")
PROJECT_RE = re.compile(r"\A[a-z][a-z0-9-]{4,28}[a-z0-9]\Z")
CURRENCY_RE = re.compile(r"\A[A-Z]{3}\Z")
SOURCE_RE = re.compile(r"\A//pubsub\.googleapis\.com/projects/([a-z][a-z0-9-]{4,28}[a-z0-9])/topics/[A-Za-z0-9._~%+-]+\Z")
SUB_RE = re.compile(r"\Aprojects/([a-z][a-z0-9-]{4,28}[a-z0-9])/subscriptions/[A-Za-z0-9._~%+-]+\Z")
_RFC3339_RE = re.compile(r"\A(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})\Z")
CONFIG_KEYS = frozenset({
    "billing_account_id", "ignored_billing_accounts", "budget_id", "expected_source", "expected_subscription",
    "target_projects", "excluded_projects", "account_scope", "armed", "currency_code",
    "budget_display_name", "not_before", "min_interval_start", "required_labels", "max_retries", "retry_delay_s",
})
# load_config's prefix for a failed read of the config file (a mounted secret is fetched at read time):
# transient, so the entry point raises and Pub/Sub redelivers; a parse or validation error is permanent.
CONFIG_READ_FAILED = "config read failed"
_SEEN: OrderedDict[tuple[str, bool], float] = OrderedDict()
# Application Default Credentials per scope, discovered once per process and refreshed when stale: discovery
# pings the metadata server, and running it on each of a run's calls multiplies the chance of a blip.
_ADC_CREDS: dict[str, Any] = {}
_ADC_LOCK = threading.Lock()


class _ValidatedConfig(dict):
    """Marker dict returned only by parse_config; cannot be forged by plain JSON dicts."""


class BillingError(RuntimeError):
    """Cloud Billing API call failure classified as transient or permanent."""

    def __init__(self, detail: str, *, status: int | None = None, transient: bool = False) -> None:
        super().__init__(detail)
        self.detail, self.status, self.transient = detail, status, transient


class TransientUnlinkError(RuntimeError):
    """Raised from the CloudEvent entry point so Pub/Sub retries an unresolved transient failure."""


def _parse_iso_utc(value: Any) -> float | None:
    if not isinstance(value, str) or "\n" in value or "\r" in value:
        return None
    m = _RFC3339_RE.fullmatch(value.strip())
    if not m:
        return None
    base, frac, tz = m.groups()
    tz = "+00:00" if tz == "Z" else tz
    norm = f"{base}.{frac[:6].ljust(6, '0')}{tz}" if frac else f"{base}{tz}"
    try:
        return datetime.fromisoformat(norm).astimezone(timezone.utc).timestamp()
    except (ValueError, OverflowError):
        return None


def _parse_projects(raw: Any, key: str, exact: int | None = None) -> tuple[list[str] | None, str | None]:
    if not isinstance(raw, list) or not all(isinstance(p, str) and PROJECT_RE.fullmatch(p) for p in raw):
        return None, f"{key}: list of valid GCP project IDs required"
    if exact is not None and len(raw) != exact:
        return None, f"{key}: exactly {exact} distinct projects required"
    if len(set(raw)) != len(raw):
        return None, f"{key}: duplicate project ID"
    return list(raw), None


def parse_config(raw: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Validate private unlink configuration; fails closed on unknown keys or scope violations."""
    if not isinstance(raw, dict):
        return None, "config must be a JSON object"
    extra = sorted(set(raw) - CONFIG_KEYS)
    if extra:
        return None, f"unknown config key: {', '.join(extra)}"
    acct, budget = raw.get("billing_account_id"), raw.get("budget_id")
    if not isinstance(acct, str) or not ACCOUNT_RE.fullmatch(acct):
        return None, "billing_account_id: invalid billing account ID"
    ignored_raw = raw.get("ignored_billing_accounts", [])
    if not isinstance(ignored_raw, list) or not all(isinstance(a, str) and ACCOUNT_RE.fullmatch(a) for a in ignored_raw):
        return None, "ignored_billing_accounts: list of valid billing account IDs required"
    if len(set(ignored_raw)) != len(ignored_raw) or acct in ignored_raw:
        return None, "ignored_billing_accounts: duplicate or overlaps billing_account_id"
    if not isinstance(budget, str) or not BUDGET_RE.fullmatch(budget):
        return None, "budget_id: invalid budget ID"
    src, sub = raw.get("expected_source"), raw.get("expected_subscription")
    src_m = SOURCE_RE.fullmatch(src) if isinstance(src, str) else None
    sub_m = SUB_RE.fullmatch(sub) if isinstance(sub, str) else None
    if not src_m or not sub_m:
        return None, "expected_source/expected_subscription: invalid Pub/Sub resource name"
    targets, err = _parse_projects(raw.get("target_projects"), "target_projects", exact=2)
    if err or targets is None:
        return None, err
    excluded, err = _parse_projects(raw.get("excluded_projects", []), "excluded_projects")
    if err or excluded is None:
        return None, err
    scope = raw.get("account_scope", "ci-only")
    if scope != "ci-only":
        return None, f"account_scope: refused non-CI-only scope {scope!r}"
    if set(targets) & set(excluded):
        return None, "target_projects overlaps excluded_projects"
    if src_m.group(1) in targets or sub_m.group(1) in targets:
        return None, "target_projects must not include topic or subscription host project"
    armed, currency = raw.get("armed", False), raw.get("currency_code", "USD")
    if not isinstance(armed, bool):
        return None, "armed: boolean required"
    if not isinstance(currency, str) or not CURRENCY_RE.fullmatch(currency):
        return None, "currency_code: 3-letter uppercase code required"
    display, nb_raw = raw.get("budget_display_name"), raw.get("not_before")
    labels = raw.get("required_labels", {"spend-guard-role": "ci-only"})
    if display is not None and (not isinstance(display, str) or not display.strip()):
        return None, "budget_display_name: non-empty string required"
    nb_ts = _parse_iso_utc(nb_raw) if nb_raw is not None else None
    if nb_raw is not None and nb_ts is None:
        return None, "not_before: valid RFC3339 timestamp required"
    mis_raw = raw.get("min_interval_start")
    mis_ts = _parse_iso_utc(mis_raw) if mis_raw is not None else None
    if mis_raw is not None and mis_ts is None:
        return None, "min_interval_start: valid RFC3339 timestamp required"
    if not isinstance(labels, dict) or not labels or not all(
            isinstance(k, str) and k and isinstance(v, str) and v for k, v in labels.items()):
        return None, "required_labels: non-empty string map required"
    retries, delay = raw.get("max_retries", 2), raw.get("retry_delay_s", 0.5)
    if isinstance(retries, bool) or not isinstance(retries, int) or not 0 <= retries <= 3:
        return None, "max_retries: integer 0..3 required"
    if isinstance(delay, bool) or not isinstance(delay, (int, float)) or not 0 <= delay <= 10 or not math.isfinite(delay):
        return None, "retry_delay_s: number 0..10 required"
    if (retries + 1) * CALL_TIMEOUT_S + delay * (2 ** retries - 1) > CALL_BUDGET_S:
        return None, f"max_retries/retry_delay_s: one call's worst case exceeds {CALL_BUDGET_S:g} s"
    return _ValidatedConfig({
        "billing_account_id": acct, "billing_account_name": f"billingAccounts/{acct}",
        "ignored_billing_accounts": frozenset(ignored_raw),
        "budget_id": budget, "expected_source": src, "expected_subscription": sub,
        "target_projects": targets, "excluded_projects": excluded, "account_scope": scope,
        "armed": armed, "currency_code": currency, "budget_display_name": display,
        "not_before": nb_raw, "not_before_ts": nb_ts, "min_interval_start": mis_raw,
        "min_interval_start_ts": mis_ts, "required_labels": labels,
        "max_retries": retries, "retry_delay_s": float(delay),
    }), None


def load_config(env: dict[str, str] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """Load and validate configuration from UNLINK_CONFIG_FILE or UNLINK_CONFIG_JSON."""
    src_env = os.environ if env is None else env
    path, inline = src_env.get("UNLINK_CONFIG_FILE", "").strip(), src_env.get("UNLINK_CONFIG_JSON", "").strip()
    try:
        if path:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
        elif inline:
            raw = json.loads(inline)
        else:
            return None, "missing UNLINK_CONFIG_FILE or UNLINK_CONFIG_JSON"
    except OSError as exc:
        return None, f"{CONFIG_READ_FAILED}: {type(exc).__name__}"
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, RecursionError) as exc:
        return None, f"config unreadable: {type(exc).__name__}"
    return parse_config(raw)


def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"non-finite JSON constant: {token}")


def parse_event(event: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Extract and validate a CloudEvent or Pub/Sub envelope carrying a billing budget notice."""
    if isinstance(event, dict):
        ev_type, source, data = event.get("type"), event.get("source"), event.get("data")
    elif hasattr(event, "data") and hasattr(event, "get"):
        ev_type, source, data = event.get("type"), event.get("source"), event.data
    else:
        return None, "invalid_event_object"
    if ev_type != EVENT_TYPE:
        return None, "wrong_event_type"
    if not isinstance(source, str) or not source:
        return None, "missing_source"
    if not isinstance(data, dict) or not isinstance(data.get("message"), dict):
        return None, "missing_pubsub_message"
    sub, msg = data.get("subscription"), data["message"]
    if not isinstance(sub, str) or not sub:
        return None, "missing_subscription"
    msg_id = msg.get("messageId") or msg.get("message_id")
    if not isinstance(msg_id, str) or not msg_id.strip():
        return None, "missing_message_id"
    pub_raw = msg.get("publishTime") or msg.get("publish_time")
    pub_ts = _parse_iso_utc(pub_raw)
    if pub_ts is None:
        return None, "invalid_publish_time"
    attrs, raw_b64 = msg.get("attributes"), msg.get("data")
    if not isinstance(attrs, dict):
        return None, "missing_attributes"
    if not isinstance(raw_b64, (str, bytes)) or not raw_b64:
        return None, "missing_payload_data"
    try:
        decoded = base64.b64decode(raw_b64, validate=True).decode("utf-8")
        payload = json.loads(decoded, parse_constant=_reject_non_finite)
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, RecursionError):
        return None, "invalid_payload_json"
    if not isinstance(payload, dict):
        return None, "payload_not_object"
    return {"source": source, "subscription": sub, "message_id": msg_id.strip(),
            "publish_time": pub_raw, "publish_ts": pub_ts, "attributes": attrs, "payload": payload}, None


class BillingApiClient:
    """Minimal Cloud Billing v1 REST client; disable_billing only ever clears billingAccountName."""

    def __init__(self, *, token_provider: Callable[[], str] | None = None, opener: Any = None,
                 timeout_s: float = CALL_TIMEOUT_S) -> None:
        self._token_provider, self._opener, self._timeout_s = token_provider, opener, timeout_s

    def _bearer(self, scope: str = BILLING_SCOPE) -> str:
        if self._token_provider is not None:
            try:
                tok = self._token_provider()
            except BillingError:
                raise
            except (TimeoutError, OSError, urllib.error.URLError, http.client.HTTPException) as exc:
                raise BillingError(f"auth transport error: {type(exc).__name__}", transient=True) from exc
            except (ValueError, RuntimeError, TypeError) as exc:
                raise BillingError(f"auth error: {type(exc).__name__}", status=401, transient=False) from exc
            if not isinstance(tok, str) or not tok:
                raise BillingError("token provider returned no access token", status=401, transient=False)
            return tok
        try:
            import google.auth
            import google.auth.exceptions as ga_exc
            from google.auth.transport.requests import Request
            import requests.exceptions as req_exc
        except ImportError as exc:
            raise BillingError(f"auth dependency missing: {type(exc).__name__}", status=401, transient=False) from exc
        try:
            with _ADC_LOCK:
                creds = _ADC_CREDS.get(scope)
                if creds is None:
                    creds, _ = google.auth.default(scopes=[scope])
                    _ADC_CREDS[scope] = creds
                if not creds.valid:
                    creds.refresh(Request())
        except (ga_exc.TransportError, req_exc.RequestException, TimeoutError, OSError, http.client.HTTPException) as exc:
            raise BillingError(f"auth transport error: {type(exc).__name__}", transient=True) from exc
        except ga_exc.RefreshError as exc:
            # The metadata server's transport failure arrives wrapped, with retryable left False.
            transient = bool(getattr(exc, "retryable", False)) or isinstance(exc.__cause__, ga_exc.TransportError)
            raise BillingError(
                f"auth refresh error: {type(exc).__name__}", status=None if transient else 401, transient=transient,
            ) from exc
        except ga_exc.DefaultCredentialsError as exc:
            # On Cloud Run (K_SERVICE set) a metadata server always exists, so failing to find one is a blip
            # (google-auth's ping swallows its own timeouts and reports no credentials). A credentials file
            # named by GOOGLE_APPLICATION_CREDENTIALS fails the same way when missing or malformed: that is setup.
            transient = bool(os.environ.get("K_SERVICE")) and not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
            raise BillingError(
                f"auth discovery error: {type(exc).__name__}", status=None if transient else 401, transient=transient,
            ) from exc
        except ga_exc.GoogleAuthError as exc:
            raise BillingError(f"auth error: {type(exc).__name__}", status=401, transient=False) from exc
        if not creds.token:
            raise BillingError("ADC returned no access token", status=401, transient=False)
        return str(creds.token)

    def _request(self, method: str, url: str, body: dict[str, Any] | None = None, *, scope: str = BILLING_SCOPE) -> dict[str, Any]:
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Authorization": f"Bearer {self._bearer(scope)}", "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=payload, headers=headers, method=method)
        open_fn = self._opener.open if self._opener is not None else urllib.request.urlopen
        try:
            with open_fn(req, timeout=self._timeout_s) as resp:
                raw_bytes = resp.read()
        except urllib.error.HTTPError as exc:
            raise BillingError(f"HTTP {exc.code}", status=exc.code, transient=exc.code in TRANSIENT_HTTP) from exc
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
            raise BillingError(f"network error: {type(exc).__name__}", transient=True) from exc
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
            raise BillingError(f"invalid JSON response: {type(exc).__name__}", transient=False) from exc
        if not isinstance(parsed, dict):
            raise BillingError("API response is not an object", transient=False)
        return parsed

    def _checked(self, project: str) -> str:
        if not isinstance(project, str) or not PROJECT_RE.fullmatch(project):
            raise BillingError(f"invalid project ID: {project}", transient=False)
        return project

    def get_billing_info(self, project: str) -> dict[str, Any]:
        return self._request("GET", f"{BILLING_BASE}/{self._checked(project)}/billingInfo", scope=BILLING_SCOPE)

    def disable_billing(self, project: str) -> dict[str, Any]:
        return self._request("PUT", f"{BILLING_BASE}/{self._checked(project)}/billingInfo",
                             {"billingAccountName": ""}, scope=BILLING_SCOPE)

    def get_project(self, project: str) -> dict[str, Any]:
        return self._request("GET", f"{CRM_BASE}/{self._checked(project)}", scope=CRM_SCOPE)


def _with_retry(fn: Callable[[], dict[str, Any]], cfg: dict[str, Any], sleep: Callable[[float], None]) -> dict[str, Any]:
    attempt = 0
    while True:
        try:
            return fn()
        except BillingError as exc:
            if not exc.transient or attempt >= cfg["max_retries"]:
                raise
            sleep(cfg["retry_delay_s"] * (2 ** attempt))
            attempt += 1


def _validate_notice(parsed: dict[str, Any], cfg: dict[str, Any]) -> tuple[str | None, bool]:
    """Validate envelope, schema, account, budget and currency. Returns (reason, is_ignored)."""
    attrs, payload = parsed["attributes"], parsed["payload"]
    envelope_checks = (
        (parsed["source"] != cfg["expected_source"], "wrong_source"),
        (parsed["subscription"] != cfg["expected_subscription"], "wrong_subscription"),
        (attrs.get("schemaVersion") != SCHEMA_VERSION, "unsupported_schema_version"),
    )
    for bad, reason in envelope_checks:
        if bad:
            return reason, False
    account = attrs.get("billingAccountId")
    if isinstance(account, str) and account in cfg["ignored_billing_accounts"]:
        return "ignored_billing_account", True
    body_checks = (
        (attrs.get("billingAccountId") != cfg["billing_account_id"], "wrong_billing_account"),
        (attrs.get("budgetId") != cfg["budget_id"], "wrong_budget_id"),
        (payload.get("currencyCode") != cfg["currency_code"], "wrong_currency"),
        (_parse_iso_utc(payload.get("costIntervalStart")) is None, "invalid_cost_interval_start"),
        (bool(cfg["budget_display_name"]) and payload.get("budgetDisplayName") != cfg["budget_display_name"],
         "wrong_budget_display_name"),
    )
    return next(((reason, False) for bad, reason in body_checks if bad), (None, False))


def _classify_cost(payload: dict[str, Any]) -> tuple[Decimal | None, str | None, bool]:
    """Return (positive_decimal, reason, is_rejection). Forecast alone returns (None, 'forecast_only', False)."""
    has_forecast = payload.get("forecastThresholdExceeded") is not None
    if "costAmount" not in payload or payload["costAmount"] is None:
        return (None, "forecast_only", False) if has_forecast else (None, "missing_cost_amount", True)
    raw = payload["costAmount"]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or (isinstance(raw, float) and not math.isfinite(raw)):
        return None, "invalid_cost_amount", True
    try:
        amount = Decimal(str(raw))
    except InvalidOperation:
        return None, "invalid_cost_amount", True
    if amount <= 0:
        return None, ("forecast_only" if has_forecast else ("zero_cost" if amount == 0 else "non_positive_cost")), False
    return amount, None, False


def _billing_fields(info: Any, project: str) -> tuple[str | None, bool | None, str | None]:
    """Validate ProjectBillingInfo proto3 JSON (omitted False/'' allowed) and return (acct, enabled, err)."""
    if not isinstance(info, dict):
        return None, None, "invalid_billing_info"
    pid, name = info.get("projectId"), info.get("name")
    if pid is None and name is None:
        return None, None, "invalid_billing_info"
    if (pid is not None and pid != project) or (name is not None and name != f"projects/{project}/billingInfo"):
        return None, None, "project_mismatch"
    acct = "" if "billingAccountName" not in info else info["billingAccountName"]
    enabled = False if "billingEnabled" not in info else info["billingEnabled"]
    if not isinstance(acct, str) or not isinstance(enabled, bool):
        return None, None, "invalid_billing_info"
    return acct, enabled, None


def _check_labels(project: str, cfg: dict[str, Any], client: Any, sleep: Callable[[float], None]) -> dict[str, Any] | None:
    if not hasattr(client, "get_project"):
        return {"action": "rejected", "reason": "project_reader_missing", "project": project, "retryable": False}
    try:
        meta = _with_retry(lambda p=project: client.get_project(p), cfg, sleep)
    except BillingError as exc:
        action = "access_refused" if exc.status in (401, 403) else "unresolved"
        return {"action": action, "reason": "project_read_failed", "project": project,
                "status": exc.status, "detail": exc.detail, "retryable": exc.transient}
    labels = meta.get("labels") if isinstance(meta, dict) else None
    if not isinstance(labels, dict) or any(
            str(k).lower() in FORBIDDEN_SCOPES or str(v).lower() in FORBIDDEN_SCOPES for k, v in labels.items()):
        return {"action": "rejected", "reason": "mixed_or_forbidden_scope", "project": project, "retryable": False}
    if any(labels.get(k) != want for k, want in cfg["required_labels"].items()):
        return {"action": "rejected", "reason": "mixed_or_forbidden_scope", "project": project, "retryable": False}
    return None


def _inspect_targets(cfg: dict[str, Any], client: Any, sleep: Callable[[float], None]) -> tuple[list[str], list[str], dict[str, Any] | None]:
    """Read and validate both target projects before any unlink call."""
    to_unlink: list[str] = []
    already: list[str] = []
    expected = cfg["billing_account_name"]
    for project in cfg["target_projects"]:
        try:
            info = _with_retry(lambda p=project: client.get_billing_info(p), cfg, sleep)
        except BillingError as exc:
            action = "access_refused" if exc.status in (401, 403) else "unresolved"
            return [], [], {"action": action, "reason": "billing_read_failed", "project": project,
                            "status": exc.status, "detail": exc.detail, "retryable": exc.transient}
        acct, enabled, err = _billing_fields(info, project)
        if err or acct is None or enabled is None:
            return [], [], {"action": "rejected", "reason": err or "invalid_billing_info", "project": project, "retryable": False}
        if acct and acct != expected:
            return [], [], {"action": "rejected", "reason": "mixed_or_changed_billing", "project": project,
                            "observed_account": acct, "retryable": False}
        if not acct and enabled:
            return [], [], {"action": "rejected", "reason": "inconsistent_billing_state", "project": project, "retryable": False}
        label_err = _check_labels(project, cfg, client, sleep)
        if label_err:
            return [], [], label_err
        (already if (acct == "" and not enabled) else to_unlink).append(project)
    return to_unlink, already, None


def _unlink_one(project: str, cfg: dict[str, Any], client: Any, sleep: Callable[[float], None]) -> dict[str, Any] | None:
    """Disable billing on one verified project and verify its resulting detached state."""
    try:
        _with_retry(lambda p=project: client.disable_billing(p), cfg, sleep)
        after = _with_retry(lambda p=project: client.get_billing_info(p), cfg, sleep)
    except BillingError as exc:
        return {"reason": "access_refused" if exc.status in (401, 403) else "api_error",
                "status": exc.status, "transient": exc.transient, "detail": exc.detail}
    acct, enabled, err = _billing_fields(after, project)
    if err or acct != "" or enabled is not False:
        return {"reason": "unlink_unverified", "status": None, "transient": True,
                "detail": err or "billing still attached after updateBillingInfo"}
    return None


def _record_seen(seen: OrderedDict[tuple[str, bool], float] | None, key: tuple[str, bool]) -> None:
    if seen is None:
        return
    seen[key] = time.time()
    seen.move_to_end(key)
    while len(seen) > SEEN_CAP:
        seen.popitem(last=False)


def _emit(
    action: str, log_fn: Callable[[dict[str, Any]], None] | None, alarm_fn: Callable[[dict[str, Any]], None] | None,
    *, reason: str = "", armed: bool = False, alarm: bool = False, retryable: bool = False,
    message_id: str | None = None, cost_amount: str | None = None, extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    severity = "INFO" if not alarm else ("WARNING" if action == "would_unlink" else ("CRITICAL" if action == "unlinked" else "ERROR"))
    rec: dict[str, Any] = {
        "event": "spend_guard_billing_unlink", "severity": severity, "action": action, "reason": reason,
        "armed": armed, "alarm": alarm, "alarm_code": action if alarm else None, "retryable": retryable,
    }
    if message_id is not None:
        rec["message_id"] = message_id
    if cost_amount is not None:
        rec["cost_amount"] = cost_amount
    if extra:
        rec.update(extra)
    if log_fn is not None:
        log_fn(rec)
    else:
        print(json.dumps(rec, sort_keys=True), file=sys.stderr, flush=True)
    if alarm and alarm_fn is not None:
        alarm_fn(rec)
    return rec


def handle_notification(
    event: Any, config: dict[str, Any] | None, client: Any, *, authenticated: bool = True,
    seen: OrderedDict[tuple[str, bool], float] | None = None, log_fn: Callable[[dict[str, Any]], None] | None = None,
    alarm_fn: Callable[[dict[str, Any]], None] | None = None, sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Evaluate one budget notification and unlink B's verified CI projects only when armed.

    `authenticated` is a test seam: the platform authenticates the push (`--no-allow-unauthenticated`),
    and the entry point always passes True.
    """
    if not authenticated:
        return _emit("rejected", log_fn, alarm_fn, reason="unauthenticated", alarm=True)
    cfg = config if isinstance(config, _ValidatedConfig) else None
    if cfg is None:
        cfg, err = parse_config(config)
        if err or cfg is None:
            return _emit("rejected", log_fn, alarm_fn, reason="invalid_config", alarm=True, extra={"detail": err or ""})
    armed = cfg["armed"]
    parsed, err = parse_event(event)
    if err or parsed is None:
        return _emit("rejected", log_fn, alarm_fn, reason=err or "invalid_event", armed=armed, alarm=True)
    msg_id = parsed["message_id"]
    interval_raw = parsed["payload"].get("costIntervalStart")
    notice = {"publish_time": parsed["publish_time"],
              "cost_interval_start": interval_raw[:64] if isinstance(interval_raw, str) else None}

    def emit(action: str, *, extra: dict[str, Any] | None = None, **kw: Any) -> dict[str, Any]:
        # Every record of a parsed notice names its period and publish time: the runbook's re-arm copies both.
        return _emit(action, log_fn, alarm_fn, extra={**notice, **(extra or {})}, **kw)

    mismatch, ignored = _validate_notice(parsed, cfg)
    if mismatch:
        return emit("ignored" if ignored else "rejected", reason=mismatch,
                    armed=armed, alarm=not ignored, message_id=msg_id)
    if cfg["not_before_ts"] is not None and parsed["publish_ts"] < cfg["not_before_ts"]:
        return emit("stale_replay", reason="publish_time_before_not_before", armed=armed, alarm=True, message_id=msg_id)
    # A notice from a budget period older than the one re-armed on (Pub/Sub may deliver late or out of
    # order) carries that period's tripped total; publish time alone cannot tell it from a fresh one.
    interval_ts = _parse_iso_utc(parsed["payload"].get("costIntervalStart"))
    if cfg["min_interval_start_ts"] is not None and (interval_ts is None or interval_ts < cfg["min_interval_start_ts"]):
        return emit("stale_period", reason="cost_interval_before_min_interval_start", armed=armed,
                    alarm=True, message_id=msg_id, extra={"min_interval_start": cfg["min_interval_start"]})
    seen_key = (msg_id, armed)
    if seen is not None and seen_key in seen:
        return emit("replayed", reason="duplicate_message_id", armed=armed, alarm=False, message_id=msg_id)
    amount, reason, rejected = _classify_cost(parsed["payload"])
    if amount is None:
        if not rejected:
            _record_seen(seen, seen_key)
        return emit("rejected" if rejected else "ignored", reason=reason or "", armed=armed, alarm=rejected, message_id=msg_id)
    cost_str = format(amount, "f")
    to_unlink, already, stop = _inspect_targets(cfg, client, sleep)
    if stop is not None:
        extra = {k: v for k, v in stop.items() if k not in ("action", "reason", "retryable")}
        return emit(stop["action"], reason=stop["reason"], armed=armed, alarm=True,
                    retryable=stop["retryable"], message_id=msg_id, cost_amount=cost_str, extra=extra)
    if not to_unlink:
        _record_seen(seen, seen_key)
        return emit("already_unlinked", reason="targets_already_detached", armed=armed,
                    alarm=False, message_id=msg_id, cost_amount=cost_str, extra={"already_unlinked": already})
    if not armed:
        _record_seen(seen, seen_key)
        return emit("would_unlink", reason="disarmed", armed=False, alarm=True,
                    message_id=msg_id, cost_amount=cost_str, extra={"would_unlink": to_unlink, "already_unlinked": already})
    unlinked: list[str] = []
    failed: dict[str, dict[str, Any]] = {}
    for project in to_unlink:
        fail = _unlink_one(project, cfg, client, sleep)
        if fail is None:
            unlinked.append(project)
        else:
            failed[project] = fail
    if not failed:
        _record_seen(seen, seen_key)
        return emit("unlinked", reason="positive_net_spend", armed=True, alarm=True,
                    message_id=msg_id, cost_amount=cost_str, extra={"unlinked": unlinked, "already_unlinked": already})
    retryable = any(item["transient"] for item in failed.values())
    all_denied = all(item["status"] in (401, 403) for item in failed.values())
    action = "partial" if (unlinked or already) else ("access_refused" if all_denied else "unresolved")
    return emit(action, reason="unlink_incomplete", armed=True, alarm=True, retryable=retryable,
                message_id=msg_id, cost_amount=cost_str, extra={"unlinked": unlinked, "already_unlinked": already, "failed": failed})


def _cloud_event(fn: Callable[[Any], dict[str, Any]]) -> Callable[[Any], dict[str, Any]]:
    return functions_framework.cloud_event(fn) if functions_framework is not None else fn


@_cloud_event
def handle_budget_event(cloud_event: Any) -> dict[str, Any]:
    """Google Cloud Run functions (Gen 2) entry point for Pub/Sub CloudEvents."""
    cfg, err = load_config()
    if err or cfg is None:
        transient = bool(err) and err.startswith(CONFIG_READ_FAILED)
        rec = _emit("rejected", None, None, reason="invalid_config", alarm=True, retryable=transient, extra={"detail": err or ""})
        if transient:
            raise TransientUnlinkError(f"rejected: {err}")
        return rec
    result = handle_notification(cloud_event, cfg, BillingApiClient(), authenticated=True, seen=_SEEN)
    if result["retryable"]:
        raise TransientUnlinkError(f"{result['action']}: {result['reason']}")
    return result

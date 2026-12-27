# billing-unlink — B-only CI billing emergency cut

Adapts Google's [billing-disable notification recipe](https://docs.cloud.google.com/billing/docs/how-to/disable-billing-with-notifications)
as a Cloud Run function (Gen 2, Python 3.12) that removes billing from **exactly two** configured
CI-only projects under billing account B when B's net-after-credits budget reports a finite positive
`costAmount`.

Default mode is **disarmed** (`"armed": false`): a positive net notification validates the source,
reads and verifies both projects' billing associations, logs a structured JSON decision, and emits
an alarm without calling `projects.updateBillingInfo`.

## Policy and invariants

1. **Authenticated source only.** Deploy the Cloud Run service with `--no-allow-unauthenticated`
   behind a dedicated Eventarc/Pub/Sub invoker identity. The handler also validates CloudEvent
   `type`, `source`, `subscription`, `attributes.schemaVersion == "1.0"`, `attributes.billingAccountId`,
   `attributes.budgetId`, `currencyCode`, and `costIntervalStart`.
2. **Actual positive net spend only.** Requires a finite numeric `costAmount > 0`. Zero cost,
   negative cost, and forecast-only alerts (`forecastThresholdExceeded` with `costAmount <= 0` or
   omitted) do nothing.
3. **Exactly two distinct CI-only projects.** `target_projects` must list exactly two distinct valid
   GCP project IDs, disjoint from `excluded_projects` and from the Pub/Sub topic and subscription
   host project. `account_scope` must be `"ci-only"`.
4. **Verify before acting.** Both targets are read with `projects.getBillingInfo` before any unlink
   call. If either target is linked to another billing account (changed, mixed, or shared), fails
   required CI-only labels, or cannot be read (a refused or failed billing or label read), the entire
   invocation is refused with an alarm and zero unlink calls.
   Every positive notice reads both projects' labels, including in disarmed mode; by default both
   must carry `spend-guard-role=ci-only`. An empty or null `required_labels` is refused.
5. **Remove and verify.** When armed, calls `PUT .../projects/{project}/billingInfo` with
   `{"billingAccountName": ""}` and re-reads `getBillingInfo` to confirm `billingEnabled == false`
   and `billingAccountName == ""`.
6. **Idempotent and retry-safe.** An already detached target is treated as completed. Transient HTTP
   408, 429, 500, 502, 503 and 504 and network failures retry with bounded backoff and raise `TransientUnlinkError` if
   still unresolved so Pub/Sub redelivers. Permanent refusals (401/403/404) do not retry in a loop
   and emit an alarm. Completed `messageId` duplicates are ignored as replays; stale deliveries
   published before `not_before`, and notices whose `costIntervalStart` is older than
   `min_interval_start` (a late delivery from the period that tripped), are refused and alarmed.
   A failed read of the mounted config, and a credential lookup that finds no metadata server on
   Cloud Run, raise for redelivery too; credentials are discovered once per process.

## Private configuration

Provide JSON via `UNLINK_CONFIG_FILE` (preferred: mounted Secret Manager secret) or
`UNLINK_CONFIG_JSON`. No real project IDs, billing IDs, or budget IDs belong in this repository.

```json
{
  "billing_account_id": "000000-111111-222222",
  "ignored_billing_accounts": ["000000-333333-444444"],
  "budget_id": "example-budget-uuid",
  "expected_source": "//pubsub.googleapis.com/projects/example-ops-host/topics/spend-guard-budget",
  "expected_subscription": "projects/example-ops-host/subscriptions/eventarc-us-west1-spend-guard-sub",
  "target_projects": ["example-ci-one", "example-ci-two"],
  "excluded_projects": ["example-yard-box"],
  "account_scope": "ci-only",
  "required_labels": {"spend-guard-role": "ci-only"},
  "armed": false,
  "currency_code": "USD",
  "budget_display_name": "spend-guard: net after credits",
  "not_before": "2026-12-16T00:00:00Z",
  "max_retries": 2,
  "retry_delay_s": 0.5
}
```

Optional keys: `ignored_billing_accounts` (`[]`: non-target billing account IDs expected on a shared
A+B budget topic — e.g. Account A — logged at `INFO` with `alarm: false` instead of firing alerts,
while any unlisted account still rejects with `alarm: true`; must not contain `billing_account_id`),
`excluded_projects` (`[]`), `account_scope` (`"ci-only"`), `armed` (`false`),
`currency_code` (`"USD"`), `budget_display_name`, `not_before`, `min_interval_start` (RFC3339; set at
re-arm, see the runbook's step 7), `required_labels` (defaults to
`{"spend-guard-role": "ci-only"}`; always calls Cloud Resource Manager `projects.get` and requires
a nonempty matching label map with no `yard`/`shared`/`mixed` keys or values), `max_retries` (`2`),
`retry_delay_s` (`0.5`). Unknown keys are refused. `max_retries` takes 0..3 and `retry_delay_s` 0..10,
and a pair whose HTTP retry budget for one call (each attempt's 15 s timeout plus the backoff) passes
60 s is refused, so an armed run's eight calls usually fit the 540 s function timeout. The budget is
not a hard limit: the 15 s bounds each socket wait (connect, each read), not a whole attempt, and DNS
lookup is unbounded. Credential discovery and token refresh fall outside it too: a run the platform
kills is redelivered, and the second alert policy below reports it.

## Dedicated project permissions (S5)

Host the Pub/Sub topic, subscriptions, Cloud Run function, and logs in a **separate host project
outside B's billing account**, with dedicated runtime and invoker identities there. Read back the
host project's billing association during S5 so B's unlink or payment suspension cannot disable
the function or its logs.

1. **Function runtime service account** (`spend-guard-unlink-fn@<host-project>.iam.gserviceaccount.com`):
   - Create the project-scoped custom role from `iam-role.yaml` on **each of the two CI-only projects
     alone** (never on the billing account, never on A's project, never on the yard project):
     - `resourcemanager.projects.get`
     - `resourcemanager.projects.deleteBillingAssignment`

     and bind it to this account on each of those two projects:

     ```bash
     gcloud iam roles create spendGuardUnlink --project=<ci-project> --file=modules/lighthouse/billing-unlink/iam-role.yaml
     gcloud projects add-iam-policy-binding <ci-project> \
       --member=serviceAccount:spend-guard-unlink-fn@<host-project>.iam.gserviceaccount.com \
       --role=projects/<ci-project>/roles/spendGuardUnlink
     ```
   - Do **not** grant `resourcemanager.projects.createBillingAssignment`, `roles/billing.projectManager`,
     or any billing-account-level role (`roles/billing.admin`, `roles/billing.user`). The one exception
     is read-only Billing Account Viewer on B, only where the write proof under Deployment shows the
     unlink needs it (record it in S5's notes).
   - Grant `roles/logging.logWriter` on the host project only (and `roles/secretmanager.secretAccessor`
     on the single config secret if using Secret Manager).
2. **Trigger invoker service account** (`spend-guard-unlink-invoker@<host-project>.iam.gserviceaccount.com`):
   - Grant `roles/run.invoker` on this Cloud Run function service alone.
   - Deploy with `--no-allow-unauthenticated`.
3. **Pub/Sub topic and subscriptions** (in the host project):
   - Grant `roles/pubsub.publisher` on the topic **only** to Google's Cloud Billing Budgets publisher
     service account (`billing-budget-alert` at `system.gserviceaccount.com`).
   - Give this function its own Eventarc subscription, separate from `burst tick`'s pull
     subscription. If both Account A and Account B publish to one shared budget topic, list Account
     A in `ignored_billing_accounts` so routine Account A deliveries do not fire the alarm (or
     connect Account B's budget to a dedicated B-only topic).
4. **Log-based alarm** (Cloud Monitoring in the host project):
   - A log-based alert policy holds one condition, so create two, each sending to the owner's
     notification channel. The first reports the function's alarms:
     `resource.type="cloud_run_revision" AND jsonPayload.event="spend_guard_billing_unlink" AND jsonPayload.alarm=true`
   - The second reports the service's errors, which catches a run that dies before it logs a decision:
     `resource.type="cloud_run_revision" AND resource.labels.service_name="spend-guard-billing-unlink" AND severity>=ERROR`

## Deployment (S5 — report-only first)

Review both projects' dependencies and apply the CI-only labels before report-only verification.
Create the private Secret Manager secret `spend-guard-unlink-config` with `"armed": false` first
(listing Account A in `ignored_billing_accounts` when using the shared A+B topic), enable the two
APIs the function calls in the host project, then deploy:

```bash
gcloud services enable cloudbilling.googleapis.com cloudresourcemanager.googleapis.com \
  --project=<host-project>
gcloud functions deploy spend-guard-billing-unlink \
  --gen2 --runtime=python312 --region=us-west1 --project=<host-project> \
  --source=modules/lighthouse/billing-unlink \
  --entry-point=handle_budget_event \
  --trigger-topic=<topic> \
  --service-account=spend-guard-unlink-fn@<host-project>.iam.gserviceaccount.com \
  --trigger-service-account=spend-guard-unlink-invoker@<host-project>.iam.gserviceaccount.com \
  --set-secrets '/etc/unlink/config.json=spend-guard-unlink-config:latest' \
  --set-env-vars UNLINK_CONFIG_FILE=/etc/unlink/config.json \
  --no-allow-unauthenticated --retry --timeout=540s
```

[`--retry`](https://docs.cloud.google.com/sdk/gcloud/reference/functions/deploy#--retry) enables
redelivery after an unresolved transient failure; raising from the handler alone does not configure
the trigger's retry policy. Read back `eventTrigger.retryPolicy` as `RETRY_POLICY_RETRY` and verify
the service lives in the independent host project before arming.

The handler needs the Eventarc trigger `--trigger-topic` creates: a Direct Pub/Sub trigger pushes a
plain Pub/Sub body, and functions-framework's conversion of it into a CloudEvent drops its
`subscription` (and its topic), so every notice it delivers is refused as `missing_subscription`.

`--gen2 --trigger-topic` creates an Eventarc-managed Pub/Sub subscription with an auto-generated
name. Read that subscription back immediately after the initial disarmed deploy and write its exact
`projects/<host-project>/subscriptions/eventarc-...` name into `expected_subscription` in
`spend-guard-unlink-config` (then redeploy or update the mounted secret version):

```bash
gcloud eventarc triggers list --location=us-west1 --project=<host-project> \
  --format='table(name,transport.pubsub.subscription)'
```

Confirm natural budget delivery (Account A ignored at `INFO` without alarming, Account B zero cost
at `INFO`) and a synthetic disarmed test log `would_unlink` and trigger the log-based alarm without
calling `updateBillingInfo`. Only after checking project dependencies, billing locks, and recovery
readiness, update the private config to `"armed": true`.

**Prove the write grant before arming.** Report-only runs never call `updateBillingInfo`, and Google's
pages disagree on whether the project-scoped `deleteBillingAssignment` alone may clear a project's
billing (the modify-project table says it may; the same page's task box also asks Billing Account
Viewer on the account). Link a throwaway project with no workload to B, create and bind the same
custom role on it, unlink it as the runtime account and read it back:

```bash
gcloud billing projects unlink <scratch-project> \
  --impersonate-service-account=spend-guard-unlink-fn@<host-project>.iam.gserviceaccount.com
gcloud billing projects describe <scratch-project>   # billingEnabled: false
```

The operator needs Service Account Token Creator on the runtime account for this step alone; remove
it afterwards. If the unlink is refused, add read-only Billing Account Viewer on B for the runtime
account, try again, and record in S5's notes which grant the write needed. If it is refused again,
leave the function disarmed, remove the Viewer grant, and take the grant question to the owner; never
widen past the limit above to make the proof pass.

## Manual recovery runbook

Never relink a project while the trigger is active and old budget messages remain live. Follow this
order:

1. **Disarm, then remove the trigger** — add a secret version with `"armed": false` (the next
   invocation reads it), then delete the function's Eventarc trigger (Eventarc has no pause verb) or
   the function itself, so delayed or retried notifications cannot re-unlink during recovery.
2. **Freeze CI starts** — run `burst arm --off` and verify no other starter can launch VMs on B.
3. **Reconcile spending** — inspect Google Cloud Billing reports and credits inventory to determine
   why net spending exceeded zero.
4. **Retire old deliveries** — advance `not_before` in private config past the last delivery
   timestamp (deleting the trigger in step 1 removed its subscription and the deliveries it held).
5. **Verify coverage** — confirm active credits, budget configuration, and card limits are intact.
6. **Relink or rebuild** — re-attach B's billing account to the two CI projects (or rebuild them if
   resources were purged after Google's grace period) and read back `projects.getBillingInfo`.
7. **Explicitly re-arm** — recreate the trigger with the function still disarmed, read its new
   subscription back into `expected_subscription` and verify its retry policy. Verify in disarmed mode until a notice
   allows the re-arm (below), then explicitly set `"armed": true` and copy two fields of that
   notice's `ignored` log record of reason `zero_cost` or `non_positive_cost` (a `forecast_only` record
   cannot tell a zero net from a notice with no `costAmount`, so it never allows the re-arm alone): its `publish_time` into `not_before` and its
   `cost_interval_start` into `min_interval_start` (every record of a parsed notice carries both;
   never work the period start out by hand, since a monthly budget's period starts at midnight
   Pacific time, `07:00Z` or `08:00Z` by daylight saving). Last, attended, undo step 2's freeze
   (`burst arm`).

**Re-arming inside the tripped budget period trips again.** `costAmount` is the period's running
total from `costIntervalStart` (the first day of the budget's period), and `not_before` filters by
publish time alone, so every fresh notice of the same month still reports the positive net that
tripped, and an armed function unlinks both projects again within hours of the relink. A disarmed
check in step 7 shows this as `would_unlink`. Re-arm only once a notice published after
`not_before` reports `costAmount <= 0` and no `would_unlink` record carries a later `publish_time`
(Pub/Sub may deliver a newer positive notice before an older zero one), normally the next period's
first notice. Until then B's CI
runs without this cut: the burst tick's credit floors and B's card limit still stand, and stopping
CI until the period resets is the safer choice. Pub/Sub may still deliver an older notice after the
re-arm (out of order, or redelivered): `not_before` at the zero notice's publish time refuses one
of the same period published before it, and `min_interval_start` one of an earlier period.

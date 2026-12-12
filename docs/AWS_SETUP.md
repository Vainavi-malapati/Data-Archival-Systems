# AWS Setup

> **Status: NOT STARTED. No AWS resources exist and none may be created without explicit approval.**
> This document is the plan that will be submitted for approval before spec 07.

## 1. Preconditions (approval gate)

Before any AWS action, the following must be presented to the user and approved:

1. The account type (personal, university or AWS Educate), the root MFA status, and the confirmed monthly budget.
2. A **cost estimate** for each resource below, with prices retrieved from the official AWS pricing pages for `ap-south-1` and the retrieval date. No prices are quoted here until they have been verified.
3. The resource inventory (§2), the IAM plan (§4) and the cleanup procedure (§6).

## 2. Planned resource inventory (live validation)

Every resource is tagged `Project=ArchivalIQ`, `Env=<staging|prod>` and `Owner=<name>`.

| Resource | Purpose | Billable? | Notes |
|---|---|---|---|
| S3 bucket `archivaliq-test-<suffix>` | Allowlisted test objects | Yes (storage, requests, retrieval, transitions) | Block Public Access on; SSE-S3; versioning (decided in spec 08) |
| CloudTrail trail with S3 **data events** for the test bucket only | Object-level access events | Yes (data events are charged per event) | Scope with advanced event selectors to the one bucket ARN |
| S3 bucket for CloudTrail logs | Trail delivery | Yes | Lifecycle expiry on the logs |
| EventBridge rule | Route `AWS API Call via CloudTrail` S3 events to SQS | Yes (custom rules on the default bus; verify) | |
| SQS queue + DLQ | Durable event delivery to the worker | Yes (requests) | Queue policy restricted to the rule ARN |
| Cognito user pool + app client | Authentication | Free tier / MAU based (verify) | Hosted UI; PKCE |
| IAM roles | Read-only and executor roles | No | §4 |
| AWS Budgets | Cost alerts at 50/80/100% | Verify the free allowance | Created **first** |
| CloudWatch log groups and metrics | Operations | Yes (ingestion and storage) | Retention set to 14–30 days |
| EC2 instance + EBS (spec 12) | Hosting | Yes | Smallest instance that passes load tests |
| Public IPv4 / Elastic IP (spec 12) | Access | Yes (public IPv4 is charged hourly; verify) | |

Excluded unless justified and approved: NAT gateway, RDS, ALB, customer-managed KMS keys, and Intelligent-Tiering on real data.

## 3. Event path

```
S3 GetObject/PutObject/... on test bucket
  → CloudTrail data event (delivery is not instantaneous: measured, never assumed)
  → EventBridge rule (source aws.s3, detail-type "AWS API Call via CloudTrail")
  → SQS queue (DLQ after N receives)
  → ArchivalIQ worker (validate → dedupe by eventID → persist → change detection)
```

Lifecycle notifications (for example `ObjectRestore:Completed`) use S3 Event Notifications to EventBridge where supported.

## 4. IAM plan

Summarised in `docs/SECURITY.md` §7. Principles:

- No IAM users with long-lived keys for the application. On EC2 use an instance profile; locally use `aws sso login` or an assumed role with temporary credentials.
- Resource ARNs are restricted to the allowlisted bucket(s) and the project queue.
- The executor role has no `s3:DeleteObject*` and is assumed only for approved operations.

## 5. Local development

Local and research modes need **no AWS access**. The application uses `FakeS3Adapter` (spec 07). Tests use moto. Never put access keys in `.env`.

## 6. Cleanup procedure (to be scripted in `scripts/aws/teardown` with dry-run first)

1. Disable the CloudTrail data-event selectors, then delete the trail.
2. Delete the EventBridge rule, then the SQS queue and DLQ.
3. Empty and delete the test bucket. Objects in Glacier storage still incur their minimum-duration charges.
4. Delete the CloudTrail log bucket after the retention period.
5. Delete the Cognito user pool, IAM roles and policies, log groups, the EC2 instance, EBS volumes and snapshots, and release the Elastic IP.
6. Verify in Cost Explorer and Tag Editor that no `Project=ArchivalIQ` resources remain.

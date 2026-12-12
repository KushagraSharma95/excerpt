---
title: Service handbook
owner: platform
---

Welcome. This handbook covers how the `orders` service is built, deployed and
operated. Start with [Deploying](#deploying) if you are on call.

# Orders service

The orders service accepts purchase requests over HTTP and writes them to
PostgreSQL. It is written in Go and runs on Kubernetes.

## Local setup

1. Install Go 1.23 and Docker.
2. Start the dependencies:

   ```sh
   docker compose up -d postgres redis
   ```

3. Run the service with `make run`. It listens on port 8080.

> [!NOTE]
> The first start runs database migrations and can take a minute.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `ORDERS_DB_URL` | none | PostgreSQL connection string |
| `ORDERS_CACHE_TTL` | `90s` | How long a price lookup is cached |
| `ORDERS_MAX_BATCH` | `250` | Largest number of orders per batch request |

Unset variables fall back to the defaults above. The service refuses to start
without `ORDERS_DB_URL`.

## Deploying

Deploys go through the `release` pipeline. See [Configuration](#configuration)
for the variables each environment must set.

### Staging

Every merge to `main` is deployed to staging automatically. Staging uses the
`orders-staging` namespace and a database that is reset every Sunday at 02:00 UTC.

- Smoke tests run after each deploy.
- A failed smoke test rolls the deploy back.

### Production

> [!WARNING]
> Never deploy to production on a Friday after 14:00 UTC.

1. Open a release pull request from `main` to `production`.
2. Wait for two approvals, one of them from the on-call engineer.
3. Merge. The pipeline deploys to one pod first (the canary).
4. After 15 minutes without alerts the pipeline rolls out to all pods.

To roll back, run:

```sh
kubectl -n orders-prod rollout undo deployment/orders
```

### Database migrations

Migrations live in `db/migrations` and run before the new pods start. A
migration must be backward compatible with the previous release, because old
and new pods run side by side during a rollout.

Long migrations, those that rewrite a table of more than ten million rows,
must be run by hand in a maintenance window that is announced 48 hours ahead.

## Operations

### Alerts

The service pages on call when the error rate exceeds 2% for five minutes or
when the p99 latency exceeds 800 ms for ten minutes.

### Runbook: queue backlog

If the `orders-outbox` queue grows beyond 10,000 messages:

1. Check the consumer logs for `connection refused`.
2. Restart the consumer: `kubectl -n orders-prod rollout restart deployment/outbox-consumer`.
3. If the backlog does not shrink within ten minutes, page the data platform team.

### Data retention

Order records are kept for seven years. Request logs are kept for 30 days and
then deleted by a nightly job.

Setext heading
--------------

A section with an old-style heading, to show that those are recognized too.

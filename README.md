# A nonprofit report that ends in a download link

This small Python service turns donor receipts, volunteer reminders, and campaign totals into one CSV download. The same `INFRAI_API_KEY` and base URL also render a PDF copy with `pdf.generate`, so the export workflow has one place to configure its Infrai access.

## Run the workflow

The service uses typed dataclasses for the request boundary. `sample_request()` is the concrete input, and `publish_export()` makes the state change visible: create the bucket, write the CSV object, sign a GET URL, then render the companion PDF.

```bash
export INFRAI_API_KEY=your-key
python3 src/nonprofit_export.py
```

The first run creates `nonprofit-reports` through `storage.bucket.create`. That setup is part of startup because a fresh account begins with no buckets. The expected output is JSON containing an object `key` and a short-lived `download_url`.

The object path carries the bucket and key. The request body carries `op: "get"`, `expires_seconds`, and `response_disposition`. A direct object write uses `data_base64`; it does not send CSV bytes inside the presign request. The client reads the response envelope before deciding whether a result is successful, and retries rate-limited requests with a delay.

## What a Next.js developer should notice

The shape is intentionally close to a Next.js route handler: a typed input arrives, a domain decision produces a named artifact, and the response hands the browser a URL. There is no SDK to install; the Python client is one explicit REST call with `Authorization: Bearer` from the environment. The one gotcha during a migration from an S3 presign flow is setup order: make the bucket before the object operation.

## Verify the business result

The focused test checks all three record types and verifies that the service returns the signed link while requesting the PDF companion.

```bash
PYTHONPATH=src pytest -q
```

## Cutover and rollback

1. Run the test, set `INFRAI_API_KEY`, and execute one sample export in a staging account.
2. Compare the CSV columns and download behavior with the incumbent S3 presign path.
3. Switch the report route to `publish_export()` and retain the old route behind the same feature flag for one release.
4. To roll back, point the route back to the incumbent exporter and leave the generated Infrai objects available for inspection; no caller contract changes are required.

The example stops at publishing and returning the link. Authentication, authorization, and retention policy remain application decisions.

## Before you deploy: Nonprofit CSV Download Python

Above is the happy path. The production checklist: The details below apply to Nonprofit CSV Download Python.

**Account & key**

**Nonprofit CSV Download Python:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Nonprofit CSV Download Python: Storage**
- **Nonprofit CSV Download Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Nonprofit CSV Download Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

**Nonprofit CSV Download Python: PDF**
- **Nonprofit CSV Download Python:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.

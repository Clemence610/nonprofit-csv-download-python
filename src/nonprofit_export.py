"""Export donor, volunteer, and campaign rows for a nonprofit dashboard."""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Protocol
from urllib import error, request


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.status = status


class ExportClient(Protocol):
    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]: ...


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.key = key
        self.base_url = base_url

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode()
        for attempt in range(4):
            req = request.Request(
                self.base_url + path,
                data=payload,
                method=method,
                headers={
                    "Authorization": f"Bearer {self.key}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with request.urlopen(req, timeout=30) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
            except error.HTTPError as exc:
                status = exc.code
                envelope = json.loads(exc.read().decode())
            except error.URLError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
                continue

            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                code = detail.get("code", "INFRAI_REQUEST_REJECTED")
                raise InfraiError(code, detail, status)
            if status == 429:
                delay = int(response.headers.get("Retry-After", 2**attempt))
                time.sleep(delay)
                continue
            return envelope.get("data", {})
        raise RuntimeError("request retry limit reached")


@dataclass(frozen=True)
class DonorReceipt:
    donor: str
    amount: float
    receipt_id: str


@dataclass(frozen=True)
class VolunteerReminder:
    volunteer: str
    shift: str
    reminder: str


@dataclass(frozen=True)
class CampaignReport:
    campaign: str
    raised: float
    donor_count: int


@dataclass(frozen=True)
class ExportRequest:
    report_name: str
    receipts: tuple[DonorReceipt, ...]
    reminders: tuple[VolunteerReminder, ...]
    campaigns: tuple[CampaignReport, ...]


def csv_bytes(export: ExportRequest) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["record_type", "name", "amount", "reference", "date"])
    for receipt in export.receipts:
        writer.writerow(["donor_receipt", receipt.donor, f"{receipt.amount:.2f}", receipt.receipt_id, ""])
    for reminder in export.reminders:
        writer.writerow(["volunteer_reminder", reminder.volunteer, "", reminder.shift, reminder.reminder])
    for campaign in export.campaigns:
        writer.writerow(["campaign_report", campaign.campaign, f"{campaign.raised:.2f}", campaign.donor_count, ""])
    return output.getvalue().encode("utf-8")


def _ensure_bucket(client: ExportClient, bucket: str) -> None:
    client.call("POST", "/v1/storage/bucket/create", {"name": bucket})


def publish_export(client: ExportClient, export: ExportRequest, bucket: str = "nonprofit-reports") -> dict[str, str]:
    _ensure_bucket(client, bucket)
    key = f"exports/{export.report_name}-{uuid.uuid4().hex}.csv"
    content = csv_bytes(export)
    client.call(
        "PUT",
        f"/v1/storage/object/put/{bucket}/{key}",
        {
            "data_base64": base64.b64encode(content).decode("ascii"),
            "content_type": "text/csv",
            "idempotency_key": key,
        },
    )
    # The canonical storage.object.presign call keeps the URL short-lived.
    download = client.call(
        "POST",
        f"/v1/storage/object/presign/{bucket}/{key}",
        {"op": "get", "expires_seconds": 900, "response_disposition": "attachment"},
    )
    html = "<h1>" + export.report_name + "</h1><p>CSV export available for download.</p>"
    client.call(
        "POST",
        "/v1/pdf/generate",
        {"html": html, "page_size": "A4", "orientation": "portrait", "store": True},
    )
    return {"key": key, "download_url": str(download["url"])}


def sample_request() -> ExportRequest:
    return ExportRequest(
        report_name="spring-campaign",
        receipts=(DonorReceipt("Maya Chen", 125.0, "rcpt-104"),),
        reminders=(VolunteerReminder("Jordan Lee", "Saturday 09:00", "Bring the welcome packs"),),
        campaigns=(CampaignReport("Spring campaign", 1250.0, 18),),
    )


if __name__ == "__main__":
    api_key = os.environ.get("INFRAI_API_KEY")
    if not api_key:
        raise SystemExit("Set INFRAI_API_KEY before running the export")
    result = publish_export(InfraiClient(api_key), sample_request())
    print(json.dumps(result, indent=2))

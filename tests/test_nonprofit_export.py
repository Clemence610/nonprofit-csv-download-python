from nonprofit_export import ExportRequest, CampaignReport, DonorReceipt, VolunteerReminder, csv_bytes, publish_export


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if "presign" in path:
            return {"url": "https://download.example/export.csv"}
        return {}


def test_export_keeps_each_nonprofit_record_type_and_returns_download_link():
    export = ExportRequest(
        "weekly",
        (DonorReceipt("Ari", 20, "r-1"),),
        (VolunteerReminder("Bo", "Tuesday", "Confirm arrival"),),
        (CampaignReport("Food drive", 80, 4),),
    )
    client = FakeClient()

    result = publish_export(client, export, "reports")

    text = csv_bytes(export).decode()
    assert "donor_receipt,Ari,20.00,r-1" in text
    assert "volunteer_reminder,Bo,,Tuesday" in text
    assert "campaign_report,Food drive,80.00,4" in text
    assert result["download_url"] == "https://download.example/export.csv"
    assert any(path == "/v1/pdf/generate" for _, path, _ in client.calls)

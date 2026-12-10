from fastapi.testclient import TestClient

from invoiceiq.api import app

client = TestClient(app)


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert "rules" in body["extractors"]


def test_extract_json(samples_dir):
    png = next(samples_dir.glob("*.png"))
    response = client.post(
        "/v1/extract",
        files=[("files", (png.name, png.read_bytes(), "image/png"))],
        data={"extractor": "rules"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["report"]["documents"] == 1
    assert body["documents"][0]["invoice"]["invoice_number"].startswith("INV-")
    assert "text" not in body["documents"][0]


def test_extract_excel(samples_dir):
    pdf = next(samples_dir.glob("*.pdf"))
    response = client.post(
        "/v1/extract/excel",
        files=[("files", (pdf.name, pdf.read_bytes(), "application/pdf"))],
    )
    assert response.status_code == 200
    assert response.content[:2] == b"PK"  # xlsx is a zip


def test_unknown_extractor_is_rejected(samples_dir):
    png = next(samples_dir.glob("*.png"))
    response = client.post(
        "/v1/extract",
        files=[("files", (png.name, png.read_bytes(), "image/png"))],
        data={"extractor": "magic"},
    )
    assert response.status_code == 400


def test_llm_without_key_gives_clear_error(samples_dir, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    png = next(samples_dir.glob("*.png"))
    response = client.post(
        "/v1/extract",
        files=[("files", (png.name, png.read_bytes(), "image/png"))],
        data={"extractor": "openai"},
    )
    assert response.status_code == 400
    assert "API key" in response.json()["detail"]


def test_web_interface_is_served():
    page = client.get("/")
    assert page.status_code == 200
    assert "InvoiceIQ" in page.text
    for asset in ("/static/styles.css", "/static/app.js", "/static/fonts/public-sans.woff2"):
        assert client.get(asset).status_code == 200


def test_health_reports_available_engines(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    available = client.get("/health").json()["available"]
    assert available == {"rules": True, "openai": False, "anthropic": True}


def test_samples_listing_and_download_blocks_traversal(samples_dir, monkeypatch):
    import invoiceiq.api as api

    monkeypatch.setattr(api, "SAMPLES_DIR", samples_dir)
    names = client.get("/v1/samples").json()
    assert names and all(not n.endswith(".json") for n in names)
    assert client.get(f"/v1/samples/{names[0]}").status_code == 200
    assert client.get("/v1/samples/ground_truth.json").status_code == 404
    assert client.get("/v1/samples/..%2Fpyproject.toml").status_code == 404


def test_preview_renders_pdf_first_page(samples_dir):
    pdf = next(samples_dir.glob("*.pdf"))
    response = client.post("/v1/preview", files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")})
    assert response.status_code == 200
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"
    bad = client.post("/v1/preview", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad.status_code == 400


def test_export_from_existing_results(samples_dir):
    png = next(samples_dir.glob("*.png"))
    body = client.post(
        "/v1/extract", files=[("files", (png.name, png.read_bytes(), "image/png"))]
    ).json()
    checks = body["documents"][0]["checks"]
    assert {c["label"] for c in checks} >= {"Total", "Line math"}
    response = client.post("/v1/export/excel", json=body["documents"])
    assert response.status_code == 200
    assert response.content[:2] == b"PK"
    assert client.post("/v1/export/excel", json=[]).status_code == 400

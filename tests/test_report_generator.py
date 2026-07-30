from pathlib import Path

from pypdf import PdfReader

from report_generator import generate_report_pdf


def sample_data() -> dict[str, object]:
    return {
        "summary": {
            "order_count": 3,
            "total_revenue": 3600,
            "average_order_value": 1200,
            "completed_count": 2,
            "processing_count": 1,
            "refunded_count": 0,
        },
        "categories": [
            {"category": "SEO", "order_count": 2, "revenue": 2400, "average_order_value": 1200},
            {"category": "Content", "order_count": 1, "revenue": 1200, "average_order_value": 1200},
        ],
        "daily": [],
        "orders": [
            {"id": 1, "order_date": "2026-07-01", "customer_name": "Acme", "category": "SEO", "status": "completed", "amount": 1500},
            {"id": 2, "order_date": "2026-07-02", "customer_name": "Northstar", "category": "Content", "status": "processing", "amount": 1200},
            {"id": 3, "order_date": "2026-07-03", "customer_name": "BluePeak", "category": "SEO", "status": "completed", "amount": 900},
        ],
    }


def test_generate_pdf_contains_expected_sections(tmp_path: Path) -> None:
    output = tmp_path / "report.pdf"
    generate_report_pdf(
        output_path=output,
        title="Quarterly Sales Report",
        report_id="test-report",
        start_date="2026-07-01",
        end_date="2026-07-31",
        data=sample_data(),
    )

    assert output.read_bytes().startswith(b"%PDF")
    reader = PdfReader(str(output))
    assert len(reader.pages) >= 2
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "Quarterly Sales Report" in text
    assert "TOTAL REVENUE" in text
    assert "Category breakdown" in text
    assert "Order detail" in text

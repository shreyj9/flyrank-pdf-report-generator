from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from report_generator import generate_report_pdf

SAMPLE_DATA = {
    "summary": {
        "order_count": 8,
        "total_revenue": 11240.50,
        "average_order_value": 1405.06,
        "completed_count": 6,
        "processing_count": 1,
        "refunded_count": 1,
    },
    "categories": [
        {"category": "Analytics", "order_count": 3, "revenue": 5200.00, "average_order_value": 1733.33},
        {"category": "SEO", "order_count": 3, "revenue": 4040.50, "average_order_value": 1346.83},
        {"category": "Content", "order_count": 2, "revenue": 2000.00, "average_order_value": 1000.00},
    ],
    "daily": [],
    "orders": [
        {"id": index, "order_date": f"2026-07-{index + 1:02d}", "customer_name": f"Sample Customer {index}", "category": ["SEO", "Content", "Analytics"][index % 3], "status": "completed", "amount": 750 + index * 125.50}
        for index in range(1, 9)
    ],
}


def main() -> None:
    output = Path("docs/sample-report.pdf")
    generate_report_pdf(
        output_path=output,
        title="Sample Sales Performance Report",
        report_id="sample-report",
        start_date="2026-07-01",
        end_date="2026-07-31",
        data=SAMPLE_DATA,
    )
    print(f"Generated {output}")


if __name__ == "__main__":
    main()

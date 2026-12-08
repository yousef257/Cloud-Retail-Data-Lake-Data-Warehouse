"""Unit tests for core data-cleansing, quarantine, and Star Schema rules."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import pandas as pd

PLATFORM_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLATFORM_ROOT / "local_validation"))

import run_pipeline as rp


class TestRetailPipeline(unittest.TestCase):
    # Verify stock code classification into product types
    def test_classify_product_rules(self) -> None:
        self.assertEqual(rp.classify_product("22423"), "Merchandise")
        self.assertEqual(rp.classify_product("85123A"), "Merchandise")
        self.assertEqual(rp.classify_product("GIFT_0001"), "Gift Voucher")
        self.assertEqual(rp.classify_product("POST"), "Shipping")
        self.assertEqual(rp.classify_product("AMAZONFEE"), "Fee")
        self.assertEqual(rp.classify_product("ADJUST2"), "Adjustment")
        self.assertEqual(rp.classify_product("D"), "Discount")
        self.assertEqual(rp.classify_product("TEST001"), "Test Record")
        self.assertEqual(rp.classify_product("DCGS0058"), "Other")

    # Verify cross-file overlap removal, quarantine rules, and field standardization
    def test_overlap_dedup_and_quarantine(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "invoice_no": "536365",
                    "stock_code": "85123a",
                    "description": " white  heart ",
                    "quantity": "6",
                    "invoice_ts": "2010-12-01 08:26:00",
                    "unit_price": "2.55",
                    "customer_id": "17850.0",
                    "country": "United Kingdom",
                    "source_file": "Year_2009-2010.csv",
                    "source_rank": 1,
                },
                {
                    "invoice_no": "536365",
                    "stock_code": "85123a",
                    "description": "white heart",
                    "quantity": "6",
                    "invoice_ts": "2010-12-01 08:26:00",
                    "unit_price": "2.55",
                    "customer_id": "17850.0",
                    "country": "United Kingdom",
                    "source_file": "Year_2010-2011.csv",
                    "source_rank": 2,
                },
                {
                    "invoice_no": "C536379",
                    "stock_code": "22423",
                    "description": "CAKESTAND",
                    "quantity": "-1",
                    "invoice_ts": "2010-12-01 09:41:00",
                    "unit_price": "12.75",
                    "customer_id": "",
                    "country": "United Kingdom",
                    "source_file": "Year_2010-2011.csv",
                    "source_rank": 2,
                },
                {
                    "invoice_no": "A506401",
                    "stock_code": "B",
                    "description": "Adjust bad debt",
                    "quantity": "1",
                    "invoice_ts": "2010-04-29 13:36:00",
                    "unit_price": "10.00",
                    "customer_id": "",
                    "country": "United Kingdom",
                    "source_file": "Year_2009-2010.csv",
                    "source_rank": 1,
                },
                {
                    "invoice_no": "536380",
                    "stock_code": "22423",
                    "description": "CAKESTAND",
                    "quantity": "1",
                    "invoice_ts": "2010-12-01 10:00:00",
                    "unit_price": "0.0",
                    "customer_id": "17850",
                    "country": "United Kingdom",
                    "source_file": "Year_2010-2011.csv",
                    "source_rank": 2,
                },
                {
                    "invoice_no": "C536381",
                    "stock_code": "22423",
                    "description": "CAKESTAND",
                    "quantity": "2",
                    "invoice_ts": "2010-12-01 10:05:00",
                    "unit_price": "12.75",
                    "customer_id": "17850",
                    "country": "United Kingdom",
                    "source_file": "Year_2010-2011.csv",
                    "source_rank": 2,
                },
            ]
        )
        raw["customer_id"] = raw["customer_id"].replace("", pd.NA)

        processed, rejected, stats = rp.to_processed(raw)
        self.assertEqual(stats["raw_rows"], 6)
        self.assertEqual(stats["dropped_cross_file_overlap"], 1)
        self.assertEqual(stats["overlap_invoices"], 1)
        self.assertEqual(stats["rejected_rows"], 3)
        self.assertEqual(stats["processed_rows"], 2)

        reasons = set(rejected["reject_reason"].tolist())
        self.assertEqual(
            reasons,
            {"INVOICE_ADJUSTMENT", "NON_POSITIVE_PRICE", "CANCEL_WITH_POSITIVE_QTY"},
        )
        sale_row = processed[processed["invoice_no"] == "536365"].iloc[0]
        self.assertEqual(sale_row["stock_code"], "85123A")
        self.assertEqual(sale_row["description"], "WHITE HEART")
        self.assertEqual(sale_row["customer_id"], "17850")


if __name__ == "__main__":
    unittest.main()

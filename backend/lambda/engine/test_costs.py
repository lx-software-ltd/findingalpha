"""Costs compare model spend, the knowledge base, and the fixed AWS estimate with 45."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import costs
import llm_budget

NOW = datetime(2026, 11, 2, tzinfo=timezone.utc)


class CostTests(unittest.TestCase):
    def test_the_total_is_the_month_plus_knowledge_base_plus_aws(self) -> None:
        with (
            patch.object(llm_budget, "spent", return_value=(Decimal("0.40"), Decimal("2.50"))),
            patch(
                "kb_status.status_payload",
                return_value={
                    "bytes": 500_000_000,
                    "retrievals": 12,
                    "cost": {"storageUsd": 2.5, "retrievalUsd": 0.01},
                },
            ),
        ):
            body = costs.summary()
        self.assertEqual(body["dayUsd"], 0.4)
        self.assertEqual(body["dayCapUsd"], 1.0)
        self.assertEqual(body["monthUsd"], 2.5)
        self.assertEqual(body["monthCapUsd"], 25.0)
        self.assertEqual(body["awsMonthlyUsd"], 8.0)
        self.assertEqual(body["ceilingUsd"], 45.0)
        self.assertEqual(body["totalUsd"], 13.01)
        self.assertEqual(body["knowledgeBase"]["retrievals"], 12)

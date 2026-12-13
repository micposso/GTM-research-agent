import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from foundry_crew.metrics import RunMetrics, Stage, count_research, count_search, current, measure


class MetricsTests(unittest.TestCase):
    def test_mixed_costs_and_searches(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        flow = SimpleNamespace(metrics=RunMetrics(directory, "DEV"))
        llm = Mock()
        llm.get_token_usage_summary.return_value = SimpleNamespace(
            prompt_tokens=1000, cached_prompt_tokens=200, completion_tokens=100,
            total_tokens=1100, successful_requests=1,
        )

        @measure("research_agent")
        async def run(flow: SimpleNamespace) -> None:
            count_search()
            await asyncio.to_thread(count_research, "returned_links", 5)
            current.get().models.append(("gpt-5.5", llm))

        asyncio.run(run(flow))
        self.assertIsNone(current.get())
        flow.metrics.stages["strategy_agent"] = Stage(models=[("gpt-5-mini", llm)])
        flow.metrics.save("success")
        data = json.loads(flow.metrics.path.read_text())
        self.assertEqual(data["search_requests"], 1)
        self.assertEqual(data["stages"]["research_agent"]["research_counts"]["returned_links"], 5)
        self.assertEqual(data["estimated_llm_usd"], 0.007505)
        self.assertEqual(data["stages"]["research_agent"]["input_tokens"], 1000)

    def test_missing_usage_is_not_free(self) -> None:
        llm = Mock()
        llm.get_token_usage_summary.return_value = SimpleNamespace(
            prompt_tokens=0, cached_prompt_tokens=0, completion_tokens=0,
            total_tokens=0, successful_requests=0,
        )
        stage = Stage(models=[("gpt-5.5", llm)])
        self.assertIsNone(stage.summary("DEV")["estimated_llm_usd"])
        self.assertEqual(stage.summary("TEST")["estimated_llm_usd"], 0)

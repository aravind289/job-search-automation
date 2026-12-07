"""Per-job time, tokens and cost from a Claude Code transcript (auto/apply_report.py)."""
import json
import tempfile
import unittest
from pathlib import Path

import apply_report as ar


def asst(mid, ts, out=100, tool=None, tid=None):
    content = [{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": tool}}] if tool else []
    return {"type": "assistant", "timestamp": ts, "message": {"id": mid, "model": "claude-opus-5-5", "content": content,
            "usage": {"input_tokens": 10, "output_tokens": out, "cache_read_input_tokens": 1000,
                      "cache_creation_input_tokens": 0}}}


def result(tid, text):
    return {"type": "user", "timestamp": "x", "message": {"content": [{"type": "tool_result", "tool_use_id": tid,
                                                                         "content": text}]}}


CLAIM = 'python3 "A/auto/apply_control.py" claim --agent Claude --url u --company Acme --title SWE'
REC = 'RESUME_FILE="/r/aravind_v3.pdf" APPLY_AGENT=Claude "A/auto/record.sh" "https://acme/1" submitted "Acme" "SWE" "ok"'
LINES = [asst("m0", "2026-12-07T15:00:00Z", tool="python3 agent_brief.py", tid="t0"),
         asst("m1", "2026-12-07T15:00:10Z", tool=CLAIM, tid="t1"), result("t1", '{"ok": true}'),
         asst("m2", "2026-12-07T15:01:00Z"), asst("m2", "2026-12-07T15:01:00Z"),  # same call split in two lines
         asst("m3", "2026-12-07T15:03:10Z", tool=REC, tid="t2"),
         asst("m4", "2026-12-07T15:03:20Z", tool=CLAIM.replace("Acme", "Beta"), tid="t3"),
         result("t3", '{"ok": false, "reason": "Already claimed"}')]


class Report(unittest.TestCase):
    def test_jobs_time_and_tokens(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.jsonl"
            p.write_text("\n".join(json.dumps(x) for x in LINES))
            jobs, between = ar.jobs_in(p)
        self.assertEqual(len(jobs), 1)  # the refused claim is not a job
        r = ar.row(jobs[0])
        self.assertEqual((r["company"], r["status"], r["resume"], r["seconds"]), ("Acme", "submitted", "aravind_v3.pdf", 180))
        self.assertEqual(r["model_calls"], 2)  # m2 counted once, plus m3
        self.assertEqual(between["calls"], 3)  # m0, m1 (before the claim result), m4
        self.assertAlmostEqual(r["cost_usd"], round(2 * (10 * 4 + 100 * 20 + 1000 * 0.2) / 1e6, 4))

    def test_record_args(self):
        self.assertEqual(ar.record_args(REC), ("https://acme/1", "submitted", "Acme", "SWE", "ok", "/r/aravind_v3.pdf"))
        self.assertIsNone(ar.record_args("ls"))


if __name__ == "__main__":
    unittest.main()

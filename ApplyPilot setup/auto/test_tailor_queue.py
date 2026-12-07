"""Automatic tailoring (auto/tailor_queue.py): which jobs are tailored, and when a tailored resume is kept. No Claude calls."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

import tailor_queue as tq

BASE = """JORDAN EXAMPLE
(555) 555-0100 | you@example.com | Remote

EXPERIENCE
Example Corp | Jan 2021 - Present
Software Engineer
• Built Kafka event services in Java and Spring Boot processing 5M+ records
• Cut API latency by 35% on Kubernetes
• Wrote React dashboards for operations
SKILLS
Java, Spring Boot, Kafka, Kubernetes, AWS, React, PostgreSQL
EDUCATION
Example University | May 2020
"""
JOB = {"title": "Backend Engineer", "description": "Backend Engineer. Java, Spring Boot, Kafka, PostgreSQL, GraphQL and "
       "Node.js services. Eager engineers with Frameworks experience. Generative AI is a plus."}


def answer(text):
    return f"Notes...\n<<<RESUME\n{text}\nRESUME>>>\n", 0.05


class Invented(unittest.TestCase):
    def test_job_post_tools_not_in_the_resume(self):
        t = BASE.replace("Wrote React", "Wrote GraphQL and Node.js")
        self.assertEqual(tq.invented(BASE, t, JOB["description"]), ["GraphQL", "Node.js"])

    def test_part_of_a_hyphenated_word(self):
        jd = JOB["description"] + " J2EE experience."
        self.assertEqual(tq.invented(BASE, BASE.replace("Built Kafka", "Built J2EE-style Kafka"), jd), ["J2EE"])

    def test_new_numbers(self):
        self.assertEqual(tq.invented(BASE, BASE.replace("35%", "45%"), JOB["description"]), ["45%"])

    def test_ordinary_words_headings_and_rewording_pass(self):
        t = "SUMMARY\nEager backend engineer.\n" + BASE.replace("Wrote React dashboards", "Frameworks: React dashboards")
        self.assertEqual(tq.invented(BASE, t, JOB["description"]), [])

    def test_generative_ai_is_flagged(self):
        self.assertEqual(tq.invented(BASE, BASE + "Generative AI\n", JOB["description"]), ["Generative AI"])


class Tailor(unittest.TestCase):
    def test_clean_version_is_kept(self):
        good = BASE.replace("SKILLS\nJava", "SKILLS\nPostgreSQL, Java")
        r = tq.tailor(BASE, JOB, ask=lambda p: answer(good))
        self.assertEqual(r["status"], "ready")
        self.assertGreaterEqual(r["ats"], r["ats_base"])

    def test_retry_removes_an_invented_tool(self):
        asks = []
        bad, fixed = BASE + "GraphQL\n", BASE

        def ask(prompt):
            asks.append(prompt)
            return answer(bad if len(asks) == 1 else fixed)
        r = tq.tailor(BASE, JOB, ask=ask)
        self.assertEqual(r["status"], "ready")
        self.assertEqual(len(asks), 2)
        self.assertIn("GraphQL", asks[1])
        self.assertAlmostEqual(r["cost"], 0.10)

    def test_rejected_when_still_invented(self):
        r = tq.tailor(BASE, JOB, ask=lambda p: answer(BASE + "GraphQL\n"))
        self.assertEqual(r["status"], "rejected")
        self.assertIn("GraphQL", r["reason"])

    def test_rejected_without_a_resume(self):
        r = tq.tailor(BASE, JOB, ask=lambda p: ("I can't do that.", 0.01))
        self.assertEqual((r["status"], r["reason"]), ("rejected", "no resume in Claude's answer"))

    def test_rejected_when_much_longer(self):
        r = tq.tailor(BASE, JOB, ask=lambda p: answer(BASE + "• Wrote React dashboards for operations\n" * 10))
        self.assertEqual(r["status"], "rejected")
        self.assertIn("longer", r["reason"])

    def test_rejected_when_ats_drops(self):
        r = tq.tailor(BASE, JOB, ask=lambda p: answer("JORDAN EXAMPLE\nshort"))
        self.assertEqual(r["status"], "rejected")
        self.assertIn("ATS", r["reason"])


class Candidates(unittest.TestCase):
    def test_only_the_band_and_watchlist_first(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "jobs.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE jobs (url TEXT, title TEXT, company TEXT, location TEXT, site TEXT, fit_score INT, "
                          "full_description TEXT, application_url TEXT, discovered_at TEXT, applied_at TEXT, strategy TEXT, "
                          "description TEXT)")
                rows = [("u5", "Software Engineer", 5, "indeed"), ("u6", "Software Engineer", 6, "indeed"),
                        ("u6w", "Backend Engineer", 6, "watchlist"), ("u7", "Software Engineer", 7, "indeed"),
                        ("u6s", "Senior Software Engineer", 6, "indeed"), ("u6v", "Software Engineer", 6, "indeed")]
                c.executemany("INSERT INTO jobs VALUES (?, ?, 'Co', 'Remote, US', ?, ?, ?, ?, '2026-12-06', NULL, '', '')",
                              [(u, t, site, s, "Visa sponsorship is not available." if u == "u6v" else "desc", "https://x/" + u)
                               for u, t, s, site in rows])
            old = (tq.DB, tq.LO, tq.HI, tq.S["need_sponsorship"])
            tq.DB, tq.LO, tq.HI, tq.S["need_sponsorship"] = db, 6, 6, True
            try:
                self.assertEqual([j["url"] for j in tq.candidates({})], ["u6w", "u6"])  # 5 and 7 out, senior and no-sponsorship out
                self.assertEqual([j["url"] for j in tq.candidates({"u6w": {}})], ["u6"])  # already tailored
            finally:
                tq.DB, tq.LO, tq.HI, tq.S["need_sponsorship"] = old


if __name__ == "__main__":
    unittest.main()

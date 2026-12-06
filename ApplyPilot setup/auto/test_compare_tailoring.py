"""Resume tailoring comparison (resume_tools/compare_tailoring.py): no Claude calls, only the local measuring."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "resume_tools"))
import compare_tailoring as ct  # noqa: E402
from ats_check import check  # noqa: E402

BASE = """JORDAN EXAMPLE
(555) 555-0100 | you@example.com | linkedin.com/in/you
EXPERIENCE
Example Corp | Jan 2021 - Present
Software Engineer
• Built Kafka event services in Java and Spring Boot processing 5M+ records
• Cut API latency by 35% on Kubernetes
SKILLS
Java, Spring Boot, Kafka, Kubernetes, AWS
EDUCATION
Example University | May 2020
"""
JD = "Senior Software Engineer\nBuild distributed systems and microservices in Java on Kubernetes with Kafka. Mentor engineers."


class Measure(unittest.TestCase):
    def test_resume_from(self):
        self.assertEqual(ct.resume_from("Report...\n<<<RESUME\nLine 1\nLine 2\nRESUME>>>\nTips"), "Line 1\nLine 2")
        self.assertEqual(ct.resume_from("no markers"), "")

    def test_jd_keywords_include_engineering_terms(self):
        kw = ct.jd_keywords(JD)
        for t in ("java", "kafka", "kubernetes", "microservice", "distributed system", "mentor"):
            self.assertIn(t, kw)

    def test_measure_flags_invented_facts(self):
        tailored = BASE.replace("Cut API latency by 35%", "Mentored 6 engineers and cut API latency by 35%") + "GraphQL\n"
        m = ct.measure(BASE, tailored, JD, ["Software Engineer"])
        self.assertEqual(m["new_numbers"], ["6"])
        self.assertIn("GraphQL", m["new_names"])
        self.assertGreater(m["jd_keywords"], ct.measure(BASE, BASE, JD, ["Software Engineer"])["jd_keywords"])

    def test_product_score_unchanged_without_a_job_post(self):
        # engineering terms only count against a job post, so the no-post score uses the product list alone
        self.assertEqual(check(BASE)["checks"][-1][0], "Job-post keywords")
        self.assertLessEqual(check(BASE)["checks"][-1][1], 15)


if __name__ == "__main__":
    unittest.main()

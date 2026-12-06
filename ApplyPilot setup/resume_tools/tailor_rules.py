"""The resume-tailoring instructions, shared by compare_tailoring.py and auto/tailor_queue.py.

2026-12-06: moved here from compare_tailoring.py. These are the rules /setup gives Claude
(.claude/commands/setup.md, section 3, step 2); on one job post they matched the job-application-optimizer
skill's ATS score within a point at half the tokens, so automatic tailoring uses them.
"""
import re

KIT_RULES = ("You tailor resumes. Rewrite the base resume for the job: a headline and summary aimed at the role, the most "
             "relevant bullets first, wording that matches the job post's terms where the base resume genuinely supports "
             "them, and skills reordered. Keep every employer, title, date, school and number exactly as in the base. "
             "Do not add experience, tools, results or responsibilities that aren't in the base resume. Keep it to one "
             "page if the base is one page.")
ASK = """Tailor my resume to the job posting below. Only use facts that are in my resume: keep every employer, title, date, school and number exactly as written, and don't add experience, tools, results or responsibilities I don't have.
End with the complete tailored resume as plain text (no tables or markdown; '•' for bullets), between a line containing only <<<RESUME and a line containing only RESUME>>>.

=== MY RESUME ===
{resume}

=== JOB POSTING ===
{jd}"""
# second try, when the first version used names or numbers that aren't in the base resume
FIX = """Your tailored resume uses these words or numbers that are not in my resume: {found}.
Remove each one, or replace it with wording from my resume. Change nothing else. Give the whole resume again between <<<RESUME and RESUME>>>."""


def resume_from(text):
    """The tailored resume between the markers, else ''."""
    m = re.search(r"<<<RESUME\s*\n(.*?)\n\s*RESUME>>>", text or "", re.S)
    return m.group(1).strip() if m else ""

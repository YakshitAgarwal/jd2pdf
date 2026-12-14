---
description: Tailor the master resume to a job description and output a one-page PDF
argument-hint: <company-role> (then paste the JD, or give a path/URL)
---

Tailor the resume for: $ARGUMENTS

Follow the rules in CLAUDE.md exactly (honesty guardrail, one page, no font changes).

1. Get the JD. If the arguments include a file path, read it; if they include pasted text, use it; otherwise ask the user to paste it. Save it to `jobs/<company-role>/jd.txt` (slugify company-role).
2. Read `master/master.json`.
3. Extract from the JD: must-have skills/tools, nice-to-haves, the domain (web3, fullstack, AI, etc.), and the seniority/intern signals.
4. Build `jobs/<company-role>/selection.json`:
   - Choose the 2–3 most relevant projects; order bullets best-first; reword bullets only to mirror JD wording for things that are already true.
   - Order skill categories and items by JD relevance; drop clearly irrelevant items.
   - Include the experience entry and achievements if relevant.
5. Run `python -X utf8 src/resume.py build jobs/<company-role>/selection.json --fill`. Fix any validation error or WARN. `--fill` adds unused master bullets/skills until the page is completely full (never invented text) and rewrites selection.json. If it still does not fit, use `--auto-trim`.
6. The page must be FULL (content reaching the bottom margin, no blank band). If a gap of more than about 15pt remains after `--fill`, the master has run out of material: tell the user which project/area needs more real bullets. Never invent bullets to fill space.
7. Render page 1 of the PDF to an image and look at it to check layout and one-page fit.
8. Report briefly: which projects/bullets were chosen and why, what was reworded (before → after), JD requirements the master does NOT cover (gaps), and the PDF path.

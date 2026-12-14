# Resume tailoring project

Goal: given a job description (JD), produce a one-page PDF resume in the same look/fonts (Lato, US Letter) as the master resume, tailored to the JD.

## Layout
- `master/master.json` — source of truth: all education, skills, experience, projects (with bullet pools + tags), achievements. The user keeps this up to date.
- `jobs/<company-role>/` — per application: `jd.txt`, `selection.json`, `resume.pdf`.
- `template/resume.css`, `src/resume.py` — renderer (HTML -> headless Chrome -> PDF) + fit check. Don't change fonts/sizes.
- `fonts/` — Lato TTFs (OFL) and icon SVGs.

## Commands
- `python -X utf8 src/resume.py build jobs/<name>/selection.json` — validate, render, fit check (exit 0 = fits on one page).
- `python -X utf8 src/resume.py build <sel> --fill` — ALWAYS use for real resumes: adds unused master bullets/skills/projects until the page is full, then stretches spacing slightly. Only master content is added.
- `python -X utf8 src/resume.py build <sel> --auto-trim` — also drops trailing bullets until it fits (rewrites selection.json).
- `python -X utf8 src/resume.py master` — render the whole master (layout baseline).
- `python -X utf8 src/resume.py compare <ref.pdf> <cand.pdf>` — dev tool: per-line position diff.

## Tailoring rules (the honesty guardrail)
1. **Only select, reorder, reword.** Everything on the resume must trace to `master.json`. Never invent skills, tools, metrics, employers, or outcomes.
2. Rewording a bullet (`"text"` override in selection.json) may change emphasis and mirror the JD's wording for things that are already true. It must not add technologies, numbers, or claims. The build warns when a reworded bullet introduces terms absent from master; treat every warning as a bug to fix.
3. Skills: only items already in master, under their existing category. Reorder categories and items by JD relevance. Dropping irrelevant items is fine.
4. Project `tech` may be reordered/subset, never extended.
5. If the JD asks for something the master lacks, say so in the summary (gap list). Do not add it.
6. Education and contact info are always included unchanged.
7. Page must be exactly ONE page AND full (no blank band at the bottom). Fill with real, unused master content only; if the master runs out, ask the user for more real bullets rather than inventing any. Prefer dropping the least relevant bullet/project/skill items over shrinking anything. Fonts and sizes never change.
8. Always open the rendered PDF as an image and check it before reporting done.

## Selection format (`jobs/<name>/selection.json`)
```json
{
  "skills":       [{"category": "Frontend", "items": ["React.js", "Next.js"]}],
  "experience":   [{"id": "onlydust", "bullets": [{"id": "od-1"}, {"id": "od-2", "text": "optional reworded text"}]}],
  "projects":     [{"id": "readquest", "tech": ["React.js", "Node.js"], "bullets": [{"id": "rq-1"}]}],
  "achievements": ["ach-1"]
}
```
Order in the file = order on the page. Order bullets best-first so `--auto-trim` drops the weakest last.

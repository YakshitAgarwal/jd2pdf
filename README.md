# Resume Tailoring

Keep one **master file** with everything you have done. Give the tool a job description and it builds a **one-page PDF resume** tailored to that job: it picks the most relevant projects and bullets, orders your skills by relevance, and fills the page, in the same look and fonts every time.

The tailoring step runs inside [Claude Code](https://claude.com/claude-code) through a `/tailor` command. The rendering and fit-checking is a plain Python script.

## Why it exists

Applying to many internships means editing the same resume over and over: choosing projects, rewording details, reordering skills. This automates that, and it will not let the resume claim things that are not in your master data.

## How it works

```
master/master.json  ──►  /tailor (Claude reads the job description)
                              │
                              ▼
                    jobs/<name>/selection.json   (which projects/bullets/skills, in what order)
                              │
                              ▼
        src/resume.py  ──►  HTML template  ──►  headless Chrome  ──►  resume.pdf
                              │
                              └─ checks it is exactly one page, then fills any blank space
```

- **`master/master.json`** – your source of truth: education, skills, experience, projects (each with a pool of bullets), achievements. Add more than fits on a page; the tool selects from it.
- **Honesty guardrail** – the build rejects a selection that uses a skill or technology not in your master, or a reworded bullet that adds numbers or technologies that were not there. Tailoring may only select, reorder and reword.
- **One full page** – `--fill` adds unused master bullets and skills until the page is full, then stretches spacing slightly. Fonts and sizes never change. Nothing is ever invented to fill space.
- **Template** – `template/resume.css` reproduces a Lato, US Letter layout with section rules, two-column rows and icon contact links. Clickable links can point at full URLs while showing short text.

## Setup

Requirements: Python 3.10+, `pip install pymupdf`, and Chrome or Edge installed (set `CHROME_PATH` if it is not found automatically).

```bash
cp master/master.example.json master/master.json   # then replace with your real details
python src/resume.py master                        # renders your whole master as a layout check
```

## Usage

In Claude Code, from this folder:

```
/tailor acme-frontend-intern   (then paste the job description)
```

You get `jobs/acme-frontend-intern/resume.pdf`, a short summary of what was chosen and why, and a list of requirements in the job description that your master does not cover.

Or build from a selection file directly:

```bash
python src/resume.py build jobs/<name>/selection.json --fill
```

The `selection.json` format is described in `CLAUDE.md`.

## Privacy

`master/master.json`, `jobs/` and all PDFs are git-ignored so your personal details stay local. Only the fictional `master.example.json` is committed.

## Roadmap

A web version: a form or resume upload to build the master data, a backend that calls the Claude API to produce the selection, and the same renderer for the PDF.

## Credits and licenses

- Fonts: [Lato](https://www.latofonts.com/) by Łukasz Dziedzic, SIL Open Font License 1.1.
- Icons: [Font Awesome Free](https://fontawesome.com/) SVGs, CC BY 4.0.

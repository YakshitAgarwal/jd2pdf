#!/usr/bin/env python
"""Resume builder: master.json + selection.json -> one-page PDF (Lato, US Letter).

Usage:
  python src/resume.py build  <selection.json> [--out resume.pdf] [--auto-trim]
  python src/resume.py master [--out master_full.pdf]        # render the whole master (baseline check)
  python src/resume.py compare <reference.pdf> <candidate.pdf>   # dev tool: line-by-line baseline diff

Honesty checks (build fails on these): unknown ids, skills/tech not present in master.
Warnings: reworded bullets that introduce terms not found anywhere in master.
"""
import argparse, html, json, os, re, shutil, subprocess, sys, tempfile, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import pymupdf  # PyMuPDF

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "master" / "master.json"
CSS = ROOT / "template" / "resume.css"
ICONS = ROOT / "fonts" / "icons"
TMP_PDF = str(ROOT / "master" / "_try.pdf")
BOTTOM_LIMIT = 756.0  # 0.5in bottom margin on US Letter (792pt)

# Spacing tighten steps, applied in order if the page overflows. Fonts are never touched.
TIGHTEN = [
    {},
    {"--sec-gap": "7pt"},
    {"--sec-gap": "6pt", "--blt-line": "13pt"},
    {"--sec-gap": "5pt", "--blt-line": "12.8pt", "--entry-gap": "0pt"},
    {"--sec-gap": "4pt", "--blt-line": "12.6pt", "--entry-gap": "0pt", "--pad-top": "32pt"},
]


def esc(s):
    return html.escape(s, quote=False)


def load_master():
    if not MASTER.exists():
        example = MASTER.with_name("master.example.json")
        print("NOTE: master/master.json not found; using the fictional master.example.json. "
              "Copy it to master/master.json and fill in your own details.")
        return json.loads(example.read_text(encoding="utf-8"))
    return json.loads(MASTER.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- selection


def full_selection(m):
    """Selection containing everything in master, in master order."""
    return {
        "skills": [{"category": s["category"], "items": list(s["items"])} for s in m["skills"]],
        "experience": [{"id": e["id"], "bullets": [{"id": b["id"]} for b in e["bullets"]]} for e in m["experience"]],
        "projects": [
            {"id": p["id"], "tech": list(p["tech"]), "bullets": [{"id": b["id"]} for b in p["bullets"]]}
            for p in m["projects"]
        ],
        "achievements": [a["id"] for a in m["achievements"]],
    }


def terms(text):
    return {t.rstrip(".,;:-/&") for t in re.findall(r"[a-z0-9][a-z0-9.+#/&-]*", text.lower())}


def resolve(m, sel):
    """Validate selection against master and return renderable content. Raises ValueError on dishonest input."""
    errs, warns = [], []
    corpus = set()
    for e in m["experience"]:
        for b in e["bullets"]:
            corpus |= terms(b["text"])
    for p in m["projects"]:
        corpus |= terms(p["name"]) | terms(" ".join(p["tech"]))
        for b in p["bullets"]:
            corpus |= terms(b["text"])
    for s in m["skills"]:
        corpus |= terms(" ".join(s["items"]))
    for a in m["achievements"]:
        corpus |= terms(a["text"])

    def bullets(owner, items, label):
        pool = {b["id"]: b for b in owner["bullets"]}
        out = []
        for ref in items:
            ref = {"id": ref} if isinstance(ref, str) else ref
            b = pool.get(ref["id"])
            if not b:
                errs.append(f"{label}: unknown bullet id '{ref['id']}'")
                continue
            text = ref.get("text", b["text"])
            if text != b["text"]:
                new = sorted(t for t in terms(text) if t not in corpus and t not in terms(b["text"]))
                if new:
                    warns.append(f"{label}/{b['id']}: reworded bullet adds terms not in master: {new}")
            out.append(text)
        return out

    skills = []
    master_skills = {s["category"]: set(s["items"]) for s in m["skills"]}
    for s in sel["skills"]:
        have = master_skills.get(s["category"])
        if have is None:
            errs.append(f"skills: unknown category '{s['category']}'")
            continue
        bad = [i for i in s["items"] if i not in have]
        if bad:
            errs.append(f"skills/{s['category']}: not in master: {bad}")
        skills.append((s["category"], s["items"]))

    exp_pool = {e["id"]: e for e in m["experience"]}
    exp = []
    for e in sel.get("experience", []):
        src = exp_pool.get(e["id"])
        if not src:
            errs.append(f"experience: unknown id '{e['id']}'")
            continue
        exp.append((src, bullets(src, e["bullets"], f"experience/{e['id']}")))

    proj_pool = {p["id"]: p for p in m["projects"]}
    projs = []
    for p in sel.get("projects", []):
        src = proj_pool.get(p["id"])
        if not src:
            errs.append(f"projects: unknown id '{p['id']}'")
            continue
        tech = p.get("tech", src["tech"])
        bad = [t for t in tech if t not in src["tech"]]
        if bad:
            errs.append(f"projects/{p['id']}: tech not in master: {bad}")
        projs.append((src, tech, bullets(src, p["bullets"], f"projects/{p['id']}")))

    ach_pool = {a["id"]: a["text"] for a in m["achievements"]}
    achs = []
    for aid in sel.get("achievements", []):
        if aid not in ach_pool:
            errs.append(f"achievements: unknown id '{aid}'")
        else:
            achs.append(ach_pool[aid])

    # numbers / tech-like tokens (digits, dots, +, #) that are not in master are fabrication, not rewording
    for w in list(warns):
        toks = w.split("[", 1)[1].rstrip("]")
        if re.search(r"\d|[.+#]", toks):
            errs.append("fabricated-looking term in " + w)
    if errs:
        raise ValueError("Selection rejected:\n  - " + "\n  - ".join(errs + ["WARN " + w for w in warns]))
    return {"skills": skills, "experience": exp, "projects": projs, "achievements": achs, "warnings": warns}


# ---------------------------------------------------------------- html


def icon(name):
    svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    return svg.replace("<svg ", '<svg aria-hidden="true" ', 1)


def link(text, url=None):
    """Visible text may be shortened; href is the full real URL when given."""
    href = url or f"https://{text}"
    return f'<a href="{esc(href)}">{esc(text)}</a>'


def build_html(m, r, tighten):
    b = m["basics"]
    o = []
    o.append("<!DOCTYPE html><html><head><meta charset='utf-8'><title>Resume</title>")
    o.append(f"<link rel='stylesheet' href='{CSS.as_uri()}'>")
    if tighten:
        o.append("<style>:root{" + ";".join(f"{k}:{v}" for k, v in tighten.items()) + "}</style>")
    o.append("</head><body><div class='page'>")
    o.append(f"<h1>{esc(b['name'])}</h1>")
    o.append(
        "<div class='contact'>"
        f"<span>{icon('email')}<a href='mailto:{esc(b['email'])}'>{esc(b['email'])}</a></span>"
        f"<span>{icon('linkedin')}{link(b['linkedin'], b.get('linkedin_url'))}</span>"
        f"<span>{icon('github')}{link(b['github'], b.get('github_url'))}</span></div>"
    )

    o.append("<h2>Education</h2><div class='sec'>")
    for e in m["education"]:
        o.append(
            f"<div class='entry'><div class='row'><span class='t'>{esc(e['school'])}</span><span class='d'>{esc(e['dates'])}</span></div>"
            f"<div class='row'><span class='s'>{esc(e['degree'])}</span><span class='l'>{esc(e['location'])}</span></div></div>"
        )
    o.append("</div>")

    if r["skills"]:
        o.append("<h2>Technical Skills</h2><div class='sec skills'>")
        for cat, items in r["skills"]:
            o.append(f"<p><b>{esc(cat)}</b>: {esc(', '.join(items))}</p>")
        o.append("</div>")

    if r["experience"]:
        o.append("<h2>Experience</h2><div class='sec lst'>")
        for e, bl in r["experience"]:
            o.append(
                f"<div class='entry'><div class='row'><span class='t'>{esc(e['org'])}</span><span class='d'>{esc(e['dates'])}</span></div>"
                f"<div class='row'><span class='s'>{esc(e['role'])}</span><span class='l'>{esc(e['location'])}</span></div>"
                f"<ul>{''.join(f'<li>{esc(x)}</li>' for x in bl)}</ul></div>"
            )
        o.append("</div>")

    if r["projects"]:
        o.append("<h2>Projects</h2><div class='sec lst'>")
        for p, tech, bl in r["projects"]:
            o.append(
                f"<div class='proj'><div class='t'>{esc(p['name'])} <span style='font-weight:400'>|</span> "
                f"<span class='stack'>{esc(', '.join(tech))}</span></div>"
                f"<ul>{''.join(f'<li>{esc(x)}</li>' for x in bl)}</ul></div>"
            )
        o.append("</div>")

    if r["achievements"]:
        o.append("<h2>Achievements</h2><div class='sec ach'><ul>")
        o.append("".join(f"<li>{esc(a)}</li>" for a in r["achievements"]))
        o.append("</ul></div>")

    o.append("</div></body></html>")
    return "\n".join(o)


# ---------------------------------------------------------------- pdf


def find_browser():
    for c in [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
    ]:
        if c and os.path.exists(c):
            return c
    raise SystemExit("No Chrome/Edge found. Set CHROME_PATH.")


def html_to_pdf(html_text, out_pdf):
    out_pdf = os.path.abspath(out_pdf)
    with tempfile.TemporaryDirectory() as td:
        # Temp HTML lives in template/ so the relative font urls in the CSS resolve identically.
        page = ROOT / "template" / f"_render_{os.getpid()}.html"
        page.write_text(html_text, encoding="utf-8")
        try:
            subprocess.run(
                [
                    find_browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={td}", f"--print-to-pdf={out_pdf}", page.as_uri(),
                ],
                check=True, capture_output=True, timeout=90,
            )
        finally:
            page.unlink(missing_ok=True)


def measure(pdf):
    d = pymupdf.open(pdf)
    last = d[len(d) - 1]
    bottoms = [b[3] for b in last.get_text("blocks")]
    bottom = max(bottoms) if bottoms else 0
    overflow = (len(d) - 1) * 792 + bottom - BOTTOM_LIMIT
    fonts = sorted({f[3].split("+")[-1] for p in d for f in p.get_fonts()})
    return {"pages": len(d), "bottom": round(bottom, 1), "overflow": round(overflow, 1), "fonts": fonts}


def build(sel, out_pdf, auto_trim=False, do_fill=False):
    m = load_master()
    sel = json.loads(json.dumps(sel))
    if do_fill:
        resolve(m, sel)  # honesty validation first
        sel, stretch, added = fill(m, sel)
        for a in added:
            print("FILL added", a)
        r = resolve(m, sel)
        html_to_pdf(build_html(m, r, stretch), out_pdf)
        info = measure(out_pdf); info["stretch"] = stretch
        if os.path.exists(TMP_PDF): os.remove(TMP_PDF)
        if info["overflow"] > 0:  # safety net
            return build(sel, out_pdf, auto_trim=True)
        return info, sel
    while True:
        r = resolve(m, sel)
        for w in r["warnings"]:
            print("WARN", w)
        for level, t in enumerate(TIGHTEN):
            html_to_pdf(build_html(m, r, t), out_pdf)
            info = measure(out_pdf)
            if info["overflow"] <= 0:
                info["tighten_level"] = level
                return info, sel
        if not auto_trim:
            info["tighten_level"] = len(TIGHTEN) - 1
            return info, sel
        # drop the last bullet of whichever project (else experience) has the most bullets
        groups = [g for g in sel.get("projects", []) if len(g["bullets"]) > 1] or [
            g for g in sel.get("experience", []) if len(g["bullets"]) > 1
        ]
        if not groups:
            return info, sel
        victim = max(groups, key=lambda g: len(g["bullets"]))
        dropped = victim["bullets"].pop()
        print("AUTO-TRIM dropped bullet", dropped if isinstance(dropped, str) else dropped["id"], "from", victim["id"])


FILL_TARGET = 744.0  # content bottom (pt) we try to reach; hard limit is BOTTOM_LIMIT


def _try(m, sel, tighten=None):
    """Render sel; return (fits, info). Does not raise on layout, only on dishonest input."""
    r = resolve(m, sel)
    html_to_pdf(build_html(m, r, tighten or {}), TMP_PDF)
    info = measure(TMP_PDF)
    return info["overflow"] <= 0, info


def _candidates(m, sel):
    """Yield (label, mutator) for every unused piece of master content, most natural first."""
    used = lambda items: {(b if isinstance(b, str) else b["id"]) for b in items}
    out = []
    for g in sel.get("projects", []):
        src = next(p for p in m["projects"] if p["id"] == g["id"])
        for b in src["bullets"]:
            if b["id"] not in used(g["bullets"]):
                out.append((f"bullet {b['id']} -> {g['id']}", lambda s, gid=g["id"], bid=b["id"]:
                            next(x for x in s["projects"] if x["id"] == gid)["bullets"].append({"id": bid})))
    for cat in m["skills"]:
        have = next((x for x in sel["skills"] if x["category"] == cat["category"]), None)
        if have is None:
            out.append((f"skill category {cat['category']}", lambda s, c=cat: s["skills"].append({"category": c["category"], "items": list(c["items"])})))
        else:
            for it in cat["items"]:
                if it not in have["items"]:
                    out.append((f"skill {it}", lambda s, c=cat["category"], i=it: next(x for x in s["skills"] if x["category"] == c)["items"].append(i)))
    for e in m["experience"]:
        have = next((x for x in sel.get("experience", []) if x["id"] == e["id"]), None)
        for b in e["bullets"]:
            if have is None or b["id"] not in used(have["bullets"]):
                def add(s, eid=e["id"], bid=b["id"]):
                    g = next((x for x in s.setdefault("experience", []) if x["id"] == eid), None)
                    if g is None:
                        g = {"id": eid, "bullets": []}; s["experience"].append(g)
                    g["bullets"].append({"id": bid})
                out.append((f"bullet {b['id']} -> experience {e['id']}", add))
    for p in m["projects"]:
        if not any(x["id"] == p["id"] for x in sel.get("projects", [])):
            def addp(s, p=p):
                s.setdefault("projects", []).append({"id": p["id"], "tech": list(p["tech"]), "bullets": [{"id": p["bullets"][0]["id"]}]})
            out.append((f"project {p['id']}", addp))
    for a in m["achievements"]:
        if a["id"] not in sel.get("achievements", []):
            out.append((f"achievement {a['id']}", lambda s, aid=a["id"]: s.setdefault("achievements", []).append(aid)))
    return out


def fill(m, sel):
    """Greedily add unused MASTER content (never invented text) until the page is full, then
    stretch spacing a little. Returns (sel, tighten, info, added_labels)."""
    added = []
    while True:
        progressed = False
        for label, mut in _candidates(m, sel):
            trial = json.loads(json.dumps(sel)); mut(trial)
            fits, info = _try(m, trial)
            if fits:
                sel = trial; added.append(label); progressed = True
                break  # candidates changed; recompute
        if not progressed:
            break
    best = {}
    for i in range(1, 15):
        t = {"--sec-gap": f"{4.9 + 0.5*i:.2f}pt", "--entry-gap": f"{1.4 + 0.15*i:.2f}pt", "--blt-gap": f"{0.12*i:.2f}pt"}
        fits, info = _try(m, sel, t)
        if not fits:
            break
        best = t
        if info["bottom"] >= FILL_TARGET + 8:
            break
    return sel, best, added


def lines(pdf):
    d = pymupdf.open(pdf)
    out = []
    for b in d[0].get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            sp = l["spans"][0]
            out.append((round(l["bbox"][0], 1), round(sp["origin"][1], 1), "".join(s["text"] for s in l["spans"])[:38]))
    return sorted(out, key=lambda t: (t[1], t[0]))


def compare(ref, cand):
    a, b = lines(ref), lines(cand)
    print(f"lines: ref={len(a)} cand={len(b)}")
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        dy = f"{y[1]-x[1]:+.1f}" if x and y else "  ?"
        dx = f"{y[0]-x[0]:+.1f}" if x and y else "  ?"
        print(f"{dy:>6} {dx:>6} | {x[2] if x else '':40} | {y[2] if y else ''}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("selection"); b.add_argument("--out"); b.add_argument("--auto-trim", action="store_true"); b.add_argument("--fill", action="store_true")
    mm = sub.add_parser("master"); mm.add_argument("--out", default=str(ROOT / "master" / "master_full.pdf"))
    c = sub.add_parser("compare"); c.add_argument("ref"); c.add_argument("cand")
    a = ap.parse_args()

    if a.cmd == "compare":
        compare(a.ref, a.cand); return
    if a.cmd == "master":
        sel, out = full_selection(load_master()), a.out
    else:
        sp = Path(a.selection)
        sel = json.loads(sp.read_text(encoding="utf-8"))
        out = a.out or str(sp.parent / "resume.pdf")
    try:
        info, final_sel = build(sel, out, auto_trim=getattr(a, "auto_trim", False), do_fill=getattr(a, "fill", False))
    except ValueError as e:
        print(e); sys.exit(2)
    print(json.dumps(info))
    if a.cmd == "build" and (a.auto_trim or a.fill):
        Path(a.selection).write_text(json.dumps(final_sel, indent=2, ensure_ascii=False), encoding="utf-8")
    if info["overflow"] > 0:
        print(f"DOES NOT FIT: over by {info['overflow']}pt. Remove a bullet or skill item and rebuild.")
        sys.exit(1)
    print("OK ->", out)


if __name__ == "__main__":
    main()

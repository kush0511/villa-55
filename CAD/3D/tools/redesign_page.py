#!/usr/bin/env python3
"""
The redesign page of the site (redesign.html): the architect team's plan for Villa 55.

Reads (nothing here is edited):
  site/review/redesign.html                      page template ({{RD:...}} placeholders)
  CAD/3D/source/review/redesign/*.svg            drawings by tools/redesign_drawings.py
  CAD/3D/source/review/redesign_notes.json       numbered callouts and captions for those drawings
  CAD/3D/source/review/team/scores.json          rubric and Vastu scores (tools/redesign_scores.py)
  CAD/3D/source/review/team/RATIONALE.md         the owner-facing explanation, rendered as HTML

Used by build_site.py; standard library only.
"""
import html
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
REVIEW = HERE.parent / "source" / "review"
DRAWINGS = REVIEW / "redesign"
LEVELS = [("ground", "Ground floor"), ("first", "First floor"), ("second", "Second floor")]


def esc(s):
    return html.escape(str(s), quote=True)


def load():
    notes = json.loads((REVIEW / "redesign_notes.json").read_text(encoding="utf-8"))
    scores = json.loads((REVIEW / "team" / "scores.json").read_text(encoding="utf-8"))
    rationale = (REVIEW / "team" / "RATIONALE.md").read_text(encoding="utf-8")
    return notes, scores, rationale


def svg_files():
    return sorted(DRAWINGS.glob("*.svg"))


def svg_size(path):
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', path.read_text(encoding="utf-8")[:2000])
    return (round(float(m.group(1))), round(float(m.group(2)))) if m else (1200, 1200)


# ------------------------------------------------------------------------------------- markdown

def inline(s):
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
    return s


LIST_RE = re.compile(r"^(- |\d+\. )")


def _table(rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    head, body = cells[0], [r for r in cells[2:]]
    th = "".join(f"<th scope=\"col\">{inline(c)}</th>" for c in head)
    trs = []
    for r in body:
        tds = "".join((f'<th scope="row">{inline(c)}</th>' if j == 0 else f'<td data-h="{esc(re.sub(r"[*`]", "", head[j]))}">{inline(c)}</td>')
                      for j, c in enumerate(r))
        cls = ' class="rv-total"' if r and r[0].startswith("**") and r[0].endswith("**") else ""
        trs.append(f"<tr{cls}>{tds}</tr>")
    return f'<div class="rd-tablewrap"><table class="rv-table rd-table"><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'


def _list(lines):
    ordered = bool(re.match(r"\d+\. ", lines[0]))
    items, cur = [], None
    for l in lines:
        m = LIST_RE.match(l)
        if m:
            cur = [l[m.end():]]
            items.append((len(m.group(1)), cur))
        else:
            cur.append(l)
    out = []
    for width, body in items:
        ded = [b[min(width, len(b) - len(b.lstrip(" "))):] if b.strip() else "" for b in body]
        while ded and not ded[-1]:
            ded.pop()
        simple = all(d and not LIST_RE.match(d) for d in ded)
        out.append("<li>" + (inline(" ".join(d.strip() for d in ded)) if simple else markdown("\n".join(ded), True)) + "</li>")
    tag = "ol" if ordered else "ul"
    return f"<{tag}>{''.join(out)}</{tag}>"


def markdown(text, nested=False):
    """The small subset RATIONALE.md uses: ## / ### headings, paragraphs, - and 1. lists (nested by indent),
    pipe tables, **bold**, *italic*, `code`."""
    lines = text.split("\n")
    out, i, n = [], 0, len(lines)
    while i < n:
        l = lines[i]
        if not l.strip():
            i += 1
        elif l.startswith("### "):
            out.append(f"<h4 class=\"rd-h4\">{inline(l[4:])}</h4>")
            i += 1
        elif l.startswith("## "):
            t = l[3:].strip()
            out.append(f'<h3 class="rd-h3" id="why-{slug(t)}">{inline(t)}</h3>')
            i += 1
        elif l.startswith("# "):
            i += 1
        elif l.startswith("|"):
            j = i
            while j < n and lines[j].startswith("|"):
                j += 1
            out.append(_table(lines[i:j]))
            i = j
        elif LIST_RE.match(l):
            ordered = bool(re.match(r"\d", l))

            def same(x):
                return bool(LIST_RE.match(x)) and bool(re.match(r"\d", x)) == ordered

            j = i + 1
            while j < n:
                if same(lines[j]) or (lines[j].startswith(" ") and lines[j].strip()):
                    j += 1
                elif not lines[j].strip():
                    k = j
                    while k < n and not lines[k].strip():
                        k += 1
                    if k < n and (lines[k].startswith(" ") or same(lines[k])):
                        j = k
                    else:
                        break
                else:
                    break
            out.append(_list([x for x in lines[i:j]]))
            i = j
        else:
            j = i
            while j < n and lines[j].strip() and not lines[j].startswith(("#", "|")) and not LIST_RE.match(lines[j]):
                j += 1
            out.append(f"<p>{inline(' '.join(x.strip() for x in lines[i:j]))}</p>")
            i = j
    return "".join(out)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"^\d+\.\s*", "", s.lower())).strip("-")


def owner_text(md):
    """RATIONALE.md is written for the owners but points at repository files and at the architects by letter.
    On the site: drop the file-pointer sentences and the italic preamble, and call the architects 'the team'."""
    md = re.sub(r"^\*For the owners.*?\*\s*$", "", md, count=1, flags=re.M)
    md = re.sub(r"[^.!?\n|]*`[^`\n]*\.(?:md|json|py)`[^.!?\n|]*[.!?](?:\s|$)", "", md)
    md = re.sub(r"\bB and the reviewer\b", "The team and the reviewer", md)
    md = re.sub(r"\bso B now scores\b", "so the team now scores", md)
    md = re.sub(r"\bB scored it\b", "The team scored it", md)
    md = re.sub(r"\bB's\b", "The team's", md)
    md = re.sub(r"\bA's\b", "The team's", md)
    return md


def sections(md):
    """Split at '## ' headings: [(title, body)]. The text before the first is dropped."""
    parts = re.split(r"^## (.+)$", md, flags=re.M)
    return [(parts[k].strip(), parts[k + 1]) for k in range(1, len(parts), 2)]


# ------------------------------------------------------------------------------------- fragments

def _figure(name, alt, caption, img_url, size, cls=""):
    u = esc(img_url(name))
    w, h = size
    return (f'<figure class="rv-fig {cls}"><a href="{u}" target="_blank" rel="noopener" aria-label="{esc(alt)}, full size">'
            f'<img src="{u}" alt="{esc(alt)}" width="{w}" height="{h}" loading="lazy" decoding="async"></a>'
            f'<figcaption>{esc(caption)} <a href="{u}" target="_blank" rel="noopener">Open full size</a></figcaption></figure>')


def _callouts(cs):
    return '<ol class="rv-notes">' + "".join(
        f'<li><span class="rv-n rv-n-chg">{esc(c["n"])}</span><div><h4>{esc(c["title"])}</h4><p>{esc(c["text"])}</p></div></li>'
        for c in cs) + "</ol>"


def frag_floors(notes, img_url, sizes):
    out = []
    for key, name in LEVELS:
        L = notes["levels"][key]
        out.append(f'<article class="rv-floor rd-floor" id="plan-{key}"><h3>{name}</h3>'
                   + _figure(key, f"{name}: the developer's plan and the redesign side by side, with numbered notes",
                             L["caption"] + " Left: as drawn by the developer. Right: the redesign; numbers match the notes.",
                             img_url, sizes[key], "rd-wide")
                   + _callouts(L["callouts"]) + "</article>")
    return "".join(out)


def frag_extra(notes, img_url, sizes):
    core = _figure("core", "Stair and lift on every floor, with a section", notes["core"]["caption"], img_url, sizes["core"])
    light = (_figure("light", "Daylight: the glass of each room, the light slot, the light-well and roof lights",
                     notes["light"]["caption"], img_url, sizes["light"]) + _callouts(notes["light"]["callouts"]))
    views = (_figure("views", "What the first-floor glass looks at: the hedge, the park and the clubhouse",
                     notes["views"]["caption"], img_url, sizes["views"]) + _callouts(notes["views"]["callouts"]))
    return core, light, views


def frag_vastu_figs(img_url, sizes):
    return '<div class="rd-vgrid">' + "".join(
        _figure(f"{key}-vastu", f"{name} redesign on the true compass, rooms coloured by Vastu fit",
                f"{name} on the true compass.", img_url, sizes[f"{key}-vastu"])
        for key, name in LEVELS if f"{key}-vastu" in sizes) + "</div>"


def _f(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def vastu_pct(scores):
    rows = scores["vastu"]["rows"]
    total = sum(r["w"] for r in rows)
    pts = {k: sum(r["w"] * r[k] for r in rows) for k in ("a", "r", "d")}
    return total, pts


def frag_scores(scores):
    rows = []
    for r in scores["rubric"]["rows"]:
        rows.append(f'<li class="rv-score rd-score"><div class="rv-score-k">{esc(r["k"])}</div>'
                    f'<div class="rv-bars rd-bars" aria-label="{_f(r["a"])} as drawn, {_f(r["r"])} light-touch, {_f(r["d"])} redesign, out of 10">'
                    f'<span class="rv-bar rv-bar-a" style="width:{r["a"] * 10:.0f}%"></span>'
                    f'<span class="rv-bar rd-bar-l" style="width:{r["r"] * 10:.0f}%"></span>'
                    f'<span class="rv-bar rv-bar-r" style="width:{r["d"] * 10:.0f}%"></span></div>'
                    f'<div class="rv-score-n rd-score-n"><b>{_f(r["d"])}</b><small>{_f(r["a"])} · {_f(r["r"])}</small></div></li>')
    return "".join(rows)


def averages(scores):
    rows = scores["rubric"]["rows"]
    return {k: sum(r[k] for r in rows) / len(rows) for k in ("a", "r", "d")}


def frag_why(md):
    allsecs = sections(owner_text(md))
    secs = [(t, b) for t, b in allsecs if not t.lower().startswith("the idea")]   # shown as the page's lede
    toc = "".join(f'<a href="#why-{slug(t)}">{esc(re.sub(r"^\d+\.\s*", "", t))}</a>' for t, _ in secs)
    body = "".join(markdown("## " + t + "\n" + b) for t, b in secs)
    return toc, body, allsecs


def render_page(template, img_url):
    notes, scores, rationale = load()
    sizes = {p.stem: svg_size(p) for p in svg_files()}
    av = averages(scores)
    total, pts = vastu_pct(scores)
    core, light, views = frag_extra(notes, img_url, sizes)
    toc, why, secs = frag_why(rationale)
    idea = next((b for t, b in secs if t.lower().startswith("the idea")), "")
    beds = scores["facts"]["bedrooms"]
    bed_li = "".join(f"<li><b>{esc(k.split('/')[1])}</b> {esc(k.split('/')[0])} floor, {v:.1f} m²</li>" for k, v in beds.items())
    rep = {
        "IDEA": markdown(idea.strip().split("\n\n")[0] if idea else ""),
        "ARCH_A": f"{av['a']:.1f}", "ARCH_L": f"{av['r']:.1f}", "ARCH_D": f"{av['d']:.2f}",
        "VASTU_A": f"{100 * pts['a'] / total:.0f}", "VASTU_L": f"{100 * pts['r'] / total:.0f}",
        "VASTU_D": f"{100 * pts['d'] / total:.0f}", "VASTU_PTS_D": _f(pts["d"]), "VASTU_TOTAL": _f(total),
        "CHECK_PASS": re.search(r"(\d+) pass", scores["checker"]).group(1),
        "CHECK_FAIL": str(len(scores["facts"]["fails"])), "CHECK_WARN": str(len(scores["facts"]["warns"])),
        "BEDROOMS": bed_li,
        "SCORES": frag_scores(scores),
        "FLOORS": frag_floors(notes, img_url, sizes),
        "CORE": core, "LIGHT": light, "VIEWS": views,
        "VASTU_FIGS": frag_vastu_figs(img_url, sizes),
        "WHY_TOC": toc, "WHY": why,
    }
    for k, v in rep.items():
        template = template.replace("{{RD:" + k + "}}", v)
    left = re.findall(r"\{\{RD:[A-Z_]+\}\}", template)
    if left:
        raise SystemExit(f"redesign page: unfilled placeholders {left}")
    return template


if __name__ == "__main__":
    import sys
    t = (HERE.parent.parent.parent / "site" / "review" / "redesign.html").read_text(encoding="utf-8")
    sys.stdout.write(render_page(t, lambda n: f"img/redesign/{n}.svg"))

"""Make docs/KILAVUZ.html and docs/GUIDE.html from the Markdown guides.

    python tools/guide_html.py            # rewrite the HTML files
    python tools/guide_html.py --check    # exit 1 if they are out of date (used by the tests)

Many Windows computers have no program for .md files, so the Guide command opens the HTML copy in the
web browser, with the pictures. Only the Markdown the guides use is supported: headings, numbered and
bulleted lists, tip boxes (> ...), tables, pictures, links, bold, italic, code and rules.
"""
import argparse
import html
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
GUIDES = {"KILAVUZ.md": "tr", "GUIDE.md": "en"}
CSS = """
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 17px; line-height: 1.55; color: #263445;
       max-width: 860px; margin: 0 auto; padding: 24px 20px 60px; background: #ffffff; }
h1 { font-size: 30px; color: #205d90; } h2 { font-size: 24px; color: #205d90; border-bottom: 2px solid #e3ebf5;
     padding-bottom: 4px; margin-top: 40px; } h3 { font-size: 20px; margin-top: 28px; }
img { max-width: 100%; border: 1px solid #d7dee8; border-radius: 6px; margin: 8px 0; }
blockquote { background: #fff8e6; border: 1px solid #f0d9a0; border-radius: 6px; margin: 14px 0; padding: 8px 14px; }
code { background: #eef3f9; padding: 1px 5px; border-radius: 4px; }
table { border-collapse: collapse; margin: 12px 0; } th, td { border: 1px solid #d7dee8; padding: 6px 10px; text-align: left; }
th { background: #e8edf4; } a { color: #205d90; } li { margin: 4px 0; } hr { border: none; border-top: 1px solid #d7dee8; }
"""


def slug(text: str) -> str:
    """GitHub-style anchor: lower case, punctuation dropped, spaces to hyphens (Turkish letters kept)."""
    text = re.sub(r"[^\w\- ]", "", text.strip().lower().replace("İ", "i"), flags=re.UNICODE)
    return text.replace(" ", "-")


def inline(text: str) -> str:
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", lambda m: f'<img src="{m.group(2)}" alt="{m.group(1)}">', out)

    def link(match: re.Match) -> str:
        target = match.group(2)
        if target.endswith(".md") and not target.startswith("http"):
            target = target[:-3] + ".html"
        return f'<a href="{target}">{match.group(1)}</a>'
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<em>\1</em>", out)
    return out


def convert(markdown: str, language: str) -> str:
    lines = markdown.splitlines()
    body: list[str] = []
    title = "Freeniture"
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        heading = re.match(r"(#{1,6})\s+(.*)", line)
        if heading:
            level, text = len(heading.group(1)), heading.group(2).strip()
            if level == 1 and title == "Freeniture":
                title = text
            body.append(f'<h{level} id="{slug(text)}">{inline(text)}</h{level}>')
            i += 1
        elif re.fullmatch(r"\s*(-{3,}|\*{3,})\s*", line):
            body.append("<hr>")
            i += 1
        elif line.startswith(">"):
            block = []
            while i < len(lines) and lines[i].startswith(">"):
                block.append(lines[i][1:].strip())
                i += 1
            body.append("<blockquote><p>" + "<br>".join(inline(b) for b in block) + "</p></blockquote>")
        elif line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            head, *rest = rows
            body.append("<table><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr>"
                        + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rest)
                        + "</table>")
        elif re.match(r"\s*(\d+\.|-|\*)\s+", line):
            ordered = bool(re.match(r"\s*\d+\.", line))
            items: list[str] = []
            while i < len(lines) and (re.match(r"\s*(\d+\.|-|\*)\s+", lines[i])
                                      or (lines[i].startswith("   ") and lines[i].strip() and items)):
                match = re.match(r"\s*(\d+\.|-|\*)\s+(.*)", lines[i])
                if match and not lines[i].startswith("   "):
                    items.append(match.group(2))
                else:                                   # continuation or a picture under the item
                    items[-1] += "<br>" + lines[i].strip() if not match else "<br>" + match.group(2)
                i += 1
            tag = "ol" if ordered else "ul"
            body.append(f"<{tag}>" + "".join(f"<li>{inline(item) if '<br>' not in item else '<br>'.join(inline(p) for p in item.split('<br>'))}</li>"
                                               for item in items) + f"</{tag}>")
        else:
            paragraph = []
            while i < len(lines) and lines[i].strip() and not re.match(r"(#{1,6}\s|>|\s*\||\s*(\d+\.|-|\*)\s+)", lines[i]):
                paragraph.append(lines[i].strip())
                i += 1
            body.append("<p>" + " ".join(inline(p) for p in paragraph) + "</p>")
    return (f'<!DOCTYPE html>\n<html lang="{language}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head>\n<body>\n"
            + "\n".join(body) + "\n</body></html>\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = []
    for name, language in GUIDES.items():
        source = DOCS / name
        target = source.with_suffix(".html")
        text = convert(source.read_text(encoding="utf-8"), language)
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                stale.append(target.name)
        else:
            target.write_text(text, encoding="utf-8", newline="\n")
            print("written", target)
    if stale:
        print("out of date:", ", ".join(stale), "- run python tools/guide_html.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

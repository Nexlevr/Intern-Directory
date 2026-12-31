#!/usr/bin/env python3
"""Add interns to interns.csv AND the README list in one go.

Run from anywhere inside the repo (needs only Python 3, no packages).

Examples
--------
  # one or more names as arguments
  python3 scripts/add_intern.py "Mahek Mitesh Patel" "Devya Nand"

  # paste a list of names (one per line), finish with Ctrl-D
  python3 scripts/add_intern.py -

  # read names from a file
  python3 scripts/add_intern.py -f names.txt

  # preview only, change nothing
  python3 scripts/add_intern.py --dry-run "Devya Nand"

  # add, then git commit (message is always "NexLevr") + push
  python3 scripts/add_intern.py --push "Mahek Mitesh Patel" "Devya Nand"

  # redraw the README list from its own rows (no new interns)
  python3 scripts/add_intern.py --rebuild

IDs continue automatically from the highest ID in interns.csv
(NEX2601579 -> NEX2601580 -> ...). The README list is rebuilt between the
<!-- list:start --> and <!-- list:end --> markers: rows are grouped in blocks
of 100, with a jump menu on top. The "listed interns" count is updated too.
"""
import argparse
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

GROUP = 100
ID_RE = re.compile(r"^NEX(\d{7})$")
COUNT_RE = re.compile(r"(<strong>)\d+(</strong> listed interns)")
ROW_RE = re.compile(r"^\| (\d+) \| `(NEX\d{7})` \| (.*) \|\s*$")
LIST_RE = re.compile(r"(<!-- list:start -->\n)(.*?)(\n<!-- list:end -->)", re.S)


def repo_root() -> Path:
    here = Path(__file__).resolve().parent
    for p in [here, *here.parents]:
        if (p / "interns.csv").exists() and (p / "README.md").exists():
            return p
    sys.exit("Could not find interns.csv + README.md. Run this inside the repo.")


def clean_name(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip().strip('"').strip()


def read_csv(path: Path):
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f, skipinitialspace=True)  # old rows have ', "Name"'
        next(reader)
        for r in reader:
            if r:
                rows.append((r[0].strip(), r[1].strip()))
    return rows


def render_list(rows):
    """rows: list of (serial, id, markdown_name). Returns the README list block."""
    groups = [rows[i:i + GROUP] for i in range(0, len(rows), GROUP)]
    nav = " &nbsp;&middot;&nbsp; ".join(
        f'<a href="#g{g[0][0]}">{g[0][0]}&ndash;{g[-1][0]}</a>' for g in groups
    )
    out = [f'<p align="center"><sub>Jump to &nbsp; {nav}</sub></p>', ""]
    for g in groups:
        lo, hi = g[0][0], g[-1][0]
        out += [
            f'<a name="g{lo}"></a>',
            "<details open>",
            f"<summary><b>Interns {lo} &ndash; {hi}</b></summary>",
            "",
            "| # | Intern ID | Intern Name |",
            "| :---: | :---: | :--- |",
        ]
        out += [f"| {s} | `{i}` | {n} |" for s, i, n in g]
        out += ["", "</details>", ""]
    return "\n".join(out).rstrip("\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help='names to add, or "-" to read from stdin')
    ap.add_argument("-f", "--file", help="text file with one name per line")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--rebuild", action="store_true", help="redraw the README list, add nobody")
    ap.add_argument("--commit", action="store_true", help="git commit after writing")
    ap.add_argument("--push", action="store_true", help="git commit and push after writing")
    args = ap.parse_args()

    names = []
    if not args.rebuild:
        if args.file:
            names += Path(args.file).read_text(encoding="utf-8").splitlines()
        if args.names == ["-"] or (not args.names and not args.file and not sys.stdin.isatty()):
            names += sys.stdin.read().splitlines()
        else:
            names += args.names
        names = [clean_name(n) for n in names if clean_name(n)]
        if not names:
            ap.error("no names given (or use --rebuild)")

    root = repo_root()
    csv_path, readme_path = root / "interns.csv", root / "README.md"
    csv_rows = read_csv(csv_path)

    ids = []
    for iid, _ in csv_rows:
        m = ID_RE.match(iid)
        if not m:
            sys.exit(f"Unexpected ID in interns.csv: {iid!r}")
        ids.append(int(m.group(1)))
    last_id = max(ids)

    readme = readme_path.read_text(encoding="utf-8")
    m = LIST_RE.search(readme)
    if not m:
        sys.exit("README.md is missing the <!-- list:start --> / <!-- list:end --> markers.")
    md_rows = []
    for line in m.group(2).split("\n"):
        r = ROW_RE.match(line)
        if r:
            md_rows.append((int(r.group(1)), r.group(2), r.group(3)))
    if len(md_rows) != len(csv_rows):
        sys.exit(f"README has {len(md_rows)} list rows but interns.csv has {len(csv_rows)}. "
                 "Fix that mismatch first so nothing gets out of sync.")
    last_serial = md_rows[-1][0] if md_rows else 0

    existing = {}
    for iid, n in csv_rows:
        existing.setdefault(n.casefold(), []).append(iid)

    new = []
    for off, name in enumerate(names, 1):
        iid = f"NEX{last_id + off}"
        new.append((last_serial + off, iid, name))
        if name.casefold() in existing:
            print(f"  note: '{name}' is already listed as {', '.join(existing[name.casefold()])} "
                  f"(adding again as {iid})", file=sys.stderr)

    total = len(csv_rows) + len(new)
    if new:
        print(f"{'Would add' if args.dry_run else 'Adding'} {len(new)} intern(s):")
        for serial, iid, name in new:
            print(f"  {serial:>5}  {iid}  {name}")
        print(f"Listed interns: {len(csv_rows)} -> {total}")
    else:
        print(f"Rebuilding the list ({total} interns)")
    if args.dry_run:
        return

    if new:
        text = csv_path.read_text(encoding="utf-8")
        if text and not text.endswith("\n"):
            text += "\n"
        buf = io.StringIO()
        for _, iid, name in new:
            buf.write(f'{iid},"{name.replace(chr(34), chr(34) * 2)}"\n')
        csv_path.write_text(text + buf.getvalue(), encoding="utf-8", newline="")

    all_rows = md_rows + [(s, i, n.replace("|", "\\|")) for s, i, n in new]
    readme = LIST_RE.sub(lambda mm: mm.group(1) + render_list(all_rows) + mm.group(3), readme, count=1)
    readme, n = COUNT_RE.subn(rf"\g<1>{total}\g<2>", readme, count=1)
    if n != 1:
        print("warning: could not find the 'listed interns' count line in README.md", file=sys.stderr)
    readme_path.write_text(readme, encoding="utf-8", newline="")
    print("Updated interns.csv and README.md" if new else "Updated README.md")

    if args.commit or args.push:
        msg = "NexLevr"  # commit message is always "NexLevr"
        subprocess.run(["git", "-C", str(root), "add", "interns.csv", "README.md"], check=True)
        subprocess.run(["git", "-C", str(root), "commit", "-m", msg], check=True)
        if args.push:
            subprocess.run(["git", "-C", str(root), "push"], check=True)


if __name__ == "__main__":
    main()

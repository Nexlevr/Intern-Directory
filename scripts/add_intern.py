#!/usr/bin/env python3
"""Add interns to interns.csv AND the README table in one go.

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

IDs continue automatically from the highest ID in interns.csv
(NEX2601579 -> NEX2601580 -> ...). The README serial number, the table row
and the "listed interns" count at the top are all updated together.
"""
import argparse
import csv
import io
import re
import subprocess
import sys
from pathlib import Path

ID_RE = re.compile(r"^NEX(\d{7})$")
COUNT_RE = re.compile(r"(<strong>)\d+(</strong> listed interns)")
ROW_RE = re.compile(r"^\| (\d+) \| `(NEX\d{7})` \| (.*) \|\s*$")


def repo_root() -> Path:
    here = Path(__file__).resolve().parent
    for p in [here, *here.parents]:
        if (p / "interns.csv").exists() and (p / "README.md").exists():
            return p
    sys.exit("Could not find interns.csv + README.md. Run this inside the repo.")


def clean_name(raw: str) -> str:
    # collapse whitespace, strip, drop wrapping quotes
    return re.sub(r"\s+", " ", raw).strip().strip('"').strip()


def read_csv(path: Path):
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f, skipinitialspace=True)  # old rows have ', "Name"'
        header = next(reader)
        for r in reader:
            if r:
                rows.append((r[0].strip(), r[1].strip()))
    return header, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help='names to add, or "-" to read from stdin')
    ap.add_argument("-f", "--file", help="text file with one name per line")
    ap.add_argument("--dry-run", action="store_true", help="show what would change, write nothing")
    ap.add_argument("--commit", action="store_true", help="git commit after writing")
    ap.add_argument("--push", action="store_true", help="git commit and push after writing")
    args = ap.parse_args()

    names = []
    if args.file:
        names += Path(args.file).read_text(encoding="utf-8").splitlines()
    if args.names == ["-"] or (not args.names and not args.file and not sys.stdin.isatty()):
        names += sys.stdin.read().splitlines()
    else:
        names += args.names
    names = [clean_name(n) for n in names if clean_name(n)]
    if not names:
        ap.error("no names given")

    root = repo_root()
    csv_path, readme_path = root / "interns.csv", root / "README.md"
    header, rows = read_csv(csv_path)

    # --- sanity checks -----------------------------------------------------
    ids = []
    for iid, _ in rows:
        m = ID_RE.match(iid)
        if not m:
            sys.exit(f"Unexpected ID in interns.csv: {iid!r}")
        ids.append(int(m.group(1)))
    last_id = max(ids)

    readme_lines = readme_path.read_text(encoding="utf-8").split("\n")
    row_idx = [i for i, l in enumerate(readme_lines) if ROW_RE.match(l)]
    if len(row_idx) != len(rows):
        sys.exit(f"README has {len(row_idx)} table rows but interns.csv has {len(rows)}. "
                 "Fix that mismatch first so nothing gets out of sync.")
    last_serial = int(ROW_RE.match(readme_lines[row_idx[-1]]).group(1))

    # --- build new entries ---------------------------------------------------
    existing = {}
    for iid, n in rows:
        existing.setdefault(n.casefold(), []).append(iid)

    new = []
    for off, name in enumerate(names, 1):
        iid = f"NEX{last_id + off}"
        serial = last_serial + off
        new.append((serial, iid, name))
        if name.casefold() in existing:
            print(f"  note: '{name}' is already listed as {', '.join(existing[name.casefold()])} "
                  f"(adding again as {iid})", file=sys.stderr)

    print(f"{'Would add' if args.dry_run else 'Adding'} {len(new)} intern(s):")
    for serial, iid, name in new:
        print(f"  {serial:>5}  {iid}  {name}")
    total = len(rows) + len(new)
    print(f"Listed interns: {len(rows)} -> {total}")
    if args.dry_run:
        return

    # --- write interns.csv ---------------------------------------------------
    text = csv_path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        text += "\n"
    buf = io.StringIO()
    for _, iid, name in new:
        buf.write(f'{iid},"{name.replace(chr(34), chr(34) * 2)}"\n')
    csv_path.write_text(text + buf.getvalue(), encoding="utf-8", newline="")

    # --- write README.md -----------------------------------------------------
    insert_at = row_idx[-1] + 1
    md_rows = [f"| {s} | `{iid}` | {name.replace('|', chr(92) + '|')} |" for s, iid, name in new]
    readme_lines[insert_at:insert_at] = md_rows
    readme = "\n".join(readme_lines)
    readme, n = COUNT_RE.subn(rf"\g<1>{total}\g<2>", readme, count=1)
    if n != 1:
        print("warning: could not find the 'listed interns' count line in README.md", file=sys.stderr)
    readme_path.write_text(readme, encoding="utf-8", newline="")
    print("Updated interns.csv and README.md")

    # --- optional git ---------------------------------------------------------
    if args.commit or args.push:
        msg = "NexLevr"  # commit message is always "NexLevr"
        subprocess.run(["git", "-C", str(root), "add", "interns.csv", "README.md"], check=True)
        subprocess.run(["git", "-C", str(root), "commit", "-m", msg], check=True)
        if args.push:
            subprocess.run(["git", "-C", str(root), "push"], check=True)


if __name__ == "__main__":
    main()

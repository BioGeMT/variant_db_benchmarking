"""Check that the benchmark queries return the same data on every system.

export   Run every query once per system and save the full results. Queries are
         read directly from data/sql_statement_queries/*.md, and each system is
         run with the same client used by the benchmark scripts in data/scripts/.
         Systems whose connection options are not given are skipped.

compare  Normalize the saved results (see NORMALIZATION below) and compare every
         system against vcf2db. Rows are compared as multisets: row order is
         ignored, duplicate rows are not.

Example:
  python src/query_equivalence.py export -o ~/equivalence/100 \
      --pg-db vcf2db_partitioned \
      --cutevariant-db cutevariant.db \
      --vcfdbr-filegt-db VCFdbR/variant_database_filegt.db \
      --vcfdbr-tablegt-db VCFdbR/variant_database_tablegt.db \
      --mongo-container vcf-miner-mongo --mongo-db vcf_miner_dev
  python src/query_equivalence.py compare -o ~/equivalence/100
"""

import argparse
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

QUERIES_DIR = Path(__file__).resolve().parent.parent / "data" / "sql_statement_queries"
SYSTEMS = ["vcf2db", "vcfdbr_filegt", "vcfdbr_tablegt", "cutevariant", "vcf-miner"]
REFERENCE = "vcf2db"

# ---------------------------------------------------------------------------
# NORMALIZATION
# These rules only undo differences in how each system stores the same data.
# They are applied identically to every system, reference included.
# ---------------------------------------------------------------------------

# vcf-miner queries that return raw documents use the VCF field names.
VCF_MINER_RENAMES = {"CHROM": "chromosome", "POS": "position", "REF": "ref", "ALT": "alt"}

# Numbers are compared by value: e.g. AF is stored as text '0.0010' in vcf2db
# and cutevariant, but parsed to 0.001 by vcf-miner.
NUMERIC_COLUMNS = {"position", "af"}

QUERIES = {
    "query1": {"columns": ["chromosome", "position", "ref", "alt"]},
    "query2": {
        "columns": ["chromosome", "position", "ref", "alt", "symbol", "consequence"],
        # vcf-miner returns whole documents (with the raw CSQ field) for the
        # matching variants, so only the variant columns can be compared.
        "columns_by_system": {"vcf-miner": ["chromosome", "position", "ref", "alt"]},
    },
    "query3": {
        "columns": ["chromosome", "position", "ref", "alt", "af", "consequence", "symbol"],
        # VCFdbR stores a combined consequence ('a&b') as one row per term;
        # the other systems keep it in a single row.
        "split": {"consequence": "&"},
    },
}


def normalize_value(column, value):
    if value is None or str(value).strip() in ("", "NA", "NaN", "nan", "None"):
        return ""
    if column in NUMERIC_COLUMNS:
        return f"{float(value):.10g}"
    return str(value).strip()


def load_rows(path, system):
    if path.suffix == ".jsonl":
        with open(path) as f:
            rows = [json.loads(line) for line in f if line.strip()]
        if system == "vcf-miner":
            rows = [{VCF_MINER_RENAMES.get(k, k): v for k, v in row.items()} for row in rows]
        return rows
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def canonical(rows, columns, split):
    result = Counter()
    for row in rows:
        expanded = [row]
        for column, sep in split.items():
            expanded = [{**r, column: part} for r in expanded for part in str(r[column]).split(sep)]
        for r in expanded:
            result[tuple(normalize_value(c, r[c]) for c in columns)] += 1
    return result


def heading_to_systems(heading):
    h = heading.lower().replace("vcf2dbr", "vcfdbr")
    if h.strip() == "vcf2db":
        return ["vcf2db"]
    if h.strip() == "cutevariant":
        return ["cutevariant"]
    if h.strip() == "vcf-miner":
        return ["vcf-miner"]
    systems = []
    if "filegt" in h:
        systems.append("vcfdbr_filegt")
    if "tablegt" in h:
        systems.append("vcfdbr_tablegt")
    return systems


def parse_query_file(path):
    """Return {system: (language, code)} for every section with a code block."""
    text = path.read_text()
    queries = {}
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        systems = heading_to_systems(heading)
        if not systems:
            continue
        block = re.search(r"^```(\w+)\n(.*?)^```", body, flags=re.MULTILINE | re.DOTALL)
        if block is None:
            print(f"  {path.stem}: no query for '{heading.strip()}', skipping")
            continue
        for system in systems:
            queries[system] = (block.group(1).lower(), block.group(2).strip())
    return queries


def run_postgres(code, out, args):
    query = code.rstrip().rstrip(";")
    copy = f"COPY ({query}) TO STDOUT WITH CSV HEADER"
    cmd = ["psql", "-h", args.pg_host, "-p", args.pg_port, "-U", args.pg_user,
           "-d", args.pg_db, "-v", "ON_ERROR_STOP=1", "-c", copy]
    with open(out, "w") as f:
        subprocess.run(cmd, stdout=f, check=True)


def run_sqlite(code, out, db_path):
    with open(out, "w") as f:
        subprocess.run(["sqlite3", "-header", "-csv", db_path, code], stdout=f, check=True)


def run_r(code, out):
    script = code + f"\nwrite.csv(results, '{out}', row.names = FALSE)\n"
    subprocess.run(["Rscript", "-e", script], check=True)


def run_mongo(code, out, args):
    code = code.rstrip().rstrip(";")
    # query1 is documented with .explain(); drop it so the documents themselves are exported
    code = re.sub(r"\.explain\([^)]*\)\s*$", "", code)
    printer = "function(doc) { print(JSON.stringify(doc)); }"
    if re.search(r"^var results\b", code, flags=re.MULTILINE):
        script = f"{code};\nresults.forEach({printer});"
    else:
        script = f"var __cursor = {code};\n__cursor.forEach({printer});"
    cmd = ["docker", "exec", args.mongo_container, "mongo", args.mongo_db, "--quiet", "--eval", script]
    with open(out, "w") as f:
        subprocess.run(cmd, stdout=f, check=True)


def count_rows(path):
    if path.suffix == ".jsonl":
        with open(path) as f:
            return sum(1 for line in f if line.strip())
    with open(path, newline="") as f:
        return max(sum(1 for _ in csv.reader(f)) - 1, 0)


def configured(system, args):
    return {
        "vcf2db": args.pg_db,
        "vcfdbr_filegt": args.vcfdbr_filegt_db,
        "vcfdbr_tablegt": args.vcfdbr_tablegt_db,
        "cutevariant": args.cutevariant_db,
        "vcf-miner": args.mongo_container and args.mongo_db,
    }[system]


def export(system, language, code, out_dir, query_name, args):
    out = out_dir / f"{query_name}_{system}.{'jsonl' if system == 'vcf-miner' else 'csv'}"
    if system == "vcf2db":
        run_postgres(code, out, args)
    elif system == "vcf-miner":
        run_mongo(code, out, args)
    elif language == "r":
        run_r(code, out.resolve())
    else:
        run_sqlite(code, out, configured(system, args))
    return out


def result_file(out_dir, query, system):
    matches = list(out_dir.glob(f"{query}_{system}.*"))
    return matches[0] if matches else None


def compare(args):
    queries = args.queries or list(QUERIES)
    summary = []
    for query in queries:
        if query not in QUERIES:
            print(f"{query}: no normalization rules defined yet, skipping")
            continue
        config = QUERIES[query]
        ref_path = result_file(args.out_dir, query, REFERENCE)
        if ref_path is None:
            print(f"{query}: no {REFERENCE} results, skipping")
            continue
        ref_rows = load_rows(ref_path, REFERENCE)
        print(query)
        for system in SYSTEMS:
            path = result_file(args.out_dir, query, system)
            if system == REFERENCE or path is None:
                continue
            columns = config.get("columns_by_system", {}).get(system, config["columns"])
            split = {c: s for c, s in config.get("split", {}).items() if c in columns}
            ref = canonical(ref_rows, columns, split)
            other = canonical(load_rows(path, system), columns, split)
            only_ref, only_other = ref - other, other - ref
            match = not only_ref and not only_other
            print(f"  {system:15} {sum(other.values()):>8} rows vs {sum(ref.values())}  "
                  f"{'MATCH' if match else 'DIFFER'}"
                  + ("" if columns == config["columns"] else f"  (compared on {', '.join(columns)})"))
            for label, diff in ((f"only in {REFERENCE}", only_ref), (f"only in {system}", only_other)):
                for row, n in list(diff.items())[:3]:
                    print(f"      {label}: {row} x{n}")
            summary.append([query, system, sum(other.values()), sum(ref.values()),
                            sum(only_ref.values()), sum(only_other.values()), match, ";".join(columns)])

    out = args.out_dir / "equivalence.csv"
    with open(out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["query", "system", "rows", "reference_rows", "only_in_reference",
                         "only_in_system", "match", "compared_columns"])
        writer.writerows(summary)
    print(f"Summary saved to {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    exp = sub.add_parser("export", help="Run the queries and save their results")
    exp.add_argument("-o", "--out-dir", required=True, type=Path,
                     help="Where results are written (keep it outside the repository)")
    exp.add_argument("-q", "--queries", nargs="+", help="Queries to run, e.g. query3 query4 (default: all)")
    exp.add_argument("-s", "--systems", nargs="+", choices=SYSTEMS, default=SYSTEMS)
    exp.add_argument("--pg-db")
    exp.add_argument("--pg-user", default="benchmark_user")
    exp.add_argument("--pg-host", default="localhost")
    exp.add_argument("--pg-port", default="5432")
    exp.add_argument("--cutevariant-db")
    exp.add_argument("--vcfdbr-filegt-db")
    exp.add_argument("--vcfdbr-tablegt-db")
    exp.add_argument("--mongo-container")
    exp.add_argument("--mongo-db")

    cmp_ = sub.add_parser("compare", help="Normalize the saved results and compare them against vcf2db")
    cmp_.add_argument("-o", "--out-dir", required=True, type=Path, help="Folder with the exported results")
    cmp_.add_argument("-q", "--queries", nargs="+", help="Queries to compare (default: all with rules)")

    args = parser.parse_args()
    if args.command == "compare":
        compare(args)
    else:
        export_all(args)


def export_all(args):
    args.out_dir.mkdir(parents=True, exist_ok=True)
    query_files = sorted(QUERIES_DIR.glob("query*.md"), key=lambda p: int(p.stem[5:]))
    if args.queries:
        query_files = [p for p in query_files if p.stem in args.queries]

    counts = []
    for path in query_files:
        print(f"{path.stem}")
        for system, (language, code) in parse_query_file(path).items():
            if system not in args.systems or not configured(system, args):
                continue
            print(f"  {system}...", end=" ", flush=True)
            try:
                out = export(system, language, code, args.out_dir, path.stem, args)
            except subprocess.CalledProcessError as e:
                print(f"FAILED ({e})")
                counts.append((path.stem, system, "failed"))
                continue
            rows = count_rows(out)
            print(f"{rows} rows")
            counts.append((path.stem, system, rows))

    with open(args.out_dir / "row_counts.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["query", "system", "rows"])
        writer.writerows(counts)
    print(f"Row counts saved to {args.out_dir / 'row_counts.csv'}")


if __name__ == "__main__":
    sys.exit(main())

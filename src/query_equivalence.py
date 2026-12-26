"""Run every benchmark query once per system and save the full results.

Queries are read directly from data/sql_statement_queries/*.md, so the exported
results come from exactly the statements documented there. Each system is run
with the same client used by the benchmark scripts in data/scripts/. Systems
whose connection options are not given are skipped.

Example:
  python src/query_equivalence.py -o ~/equivalence/100 \
      --pg-db vcf2db_partitioned \
      --cutevariant-db cutevariant.db \
      --vcfdbr-filegt-db VCFdbR/variant_database_filegt.db \
      --vcfdbr-tablegt-db VCFdbR/variant_database_tablegt.db \
      --mongo-container vcf-miner-mongo --mongo-db vcf_miner_dev
"""

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

QUERIES_DIR = Path(__file__).resolve().parent.parent / "data" / "sql_statement_queries"
SYSTEMS = ["vcf2db", "vcfdbr_filegt", "vcfdbr_tablegt", "cutevariant", "vcf-miner"]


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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-o", "--out-dir", required=True, type=Path,
                        help="Where results are written (keep it outside the repository)")
    parser.add_argument("-q", "--queries", nargs="+", help="Queries to run, e.g. query3 query4 (default: all)")
    parser.add_argument("-s", "--systems", nargs="+", choices=SYSTEMS, default=SYSTEMS)
    parser.add_argument("--pg-db")
    parser.add_argument("--pg-user", default="benchmark_user")
    parser.add_argument("--pg-host", default="localhost")
    parser.add_argument("--pg-port", default="5432")
    parser.add_argument("--cutevariant-db")
    parser.add_argument("--vcfdbr-filegt-db")
    parser.add_argument("--vcfdbr-tablegt-db")
    parser.add_argument("--mongo-container")
    parser.add_argument("--mongo-db")
    args = parser.parse_args()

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

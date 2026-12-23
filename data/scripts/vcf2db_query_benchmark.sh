#!/bin/bash
# Benchmark a SQL query on the vcf2db PostgreSQL database with cold and warm runs.
# Timings are appended to the output file as "cache,timing" lines.
# Cold runs restart PostgreSQL and drop the OS page cache, so they need sudo.

usage() {
    cat <<EOF
Usage: $0 -f QUERY_FILE -d DB_NAME -o OUTPUT_FILE [options]

Required:
  -f QUERY_FILE    File containing the SQL query to benchmark
  -d DB_NAME       Database name
  -o OUTPUT_FILE   File where timings are appended

Options:
  -U DB_USER       Database user        (default: benchmark_user)
  -H DB_HOST       Database host        (default: localhost)
  -p DB_PORT       Database port        (default: 5432)
  -c COLD_RUNS     Number of cold runs  (default: 3)
  -w WARM_RUNS     Number of warm runs  (default: 3)
  -h               Show this help

Example:
  $0 -f query7.sql -d vcf2db_partitioned -o query7_benchmark.log
EOF
}

DB_USER="benchmark_user"
DB_HOST="localhost"
DB_PORT="5432"
COLD_RUNS=3
WARM_RUNS=3

while getopts "f:d:o:U:H:p:c:w:h" opt; do
    case "$opt" in
        f) QUERY_FILE="$OPTARG" ;;
        d) DB_NAME="$OPTARG" ;;
        o) LOG_FILE="$OPTARG" ;;
        U) DB_USER="$OPTARG" ;;
        H) DB_HOST="$OPTARG" ;;
        p) DB_PORT="$OPTARG" ;;
        c) COLD_RUNS="$OPTARG" ;;
        w) WARM_RUNS="$OPTARG" ;;
        h) usage; exit 0 ;;
        *) usage; exit 1 ;;
    esac
done

if [[ -z "$QUERY_FILE" || -z "$DB_NAME" || -z "$LOG_FILE" ]]; then
    usage
    exit 1
fi

if [[ ! -f "$QUERY_FILE" ]]; then
    echo "Query file not found: $QUERY_FILE" >&2
    exit 1
fi

QUERY=$(cat "$QUERY_FILE")

echo "Running PostgreSQL query: $COLD_RUNS cold + $WARM_RUNS warm..."

# Cold runs (with cache clearing)
for ((i = 1; i <= COLD_RUNS; i++)); do
    echo "Cold run $i/$COLD_RUNS..."

    # Restart PostgreSQL to clear internal cache
    sudo systemctl restart postgresql
    sleep 3  # Wait for PostgreSQL to be ready

    # Clear OS page cache
    sudo sync
    sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'

    sleep 1

    START=$(date +%s.%N)
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "$QUERY" > /dev/null
    END=$(date +%s.%N)

    EXEC_TIME=$(echo "$END - $START" | bc)

    echo "cold,$EXEC_TIME" >> "$LOG_FILE"
    echo "  Execution time: $EXEC_TIME seconds"
done

# Warm runs (without cache clearing)
for ((i = 1; i <= WARM_RUNS; i++)); do
    echo "Warm run $i/$WARM_RUNS..."

    START=$(date +%s.%N)
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "$QUERY" > /dev/null
    END=$(date +%s.%N)

    EXEC_TIME=$(echo "$END - $START" | bc)

    echo "warm,$EXEC_TIME" >> "$LOG_FILE"
    echo "  Execution time: $EXEC_TIME seconds"
done

echo "Done! Timings saved to $LOG_FILE"

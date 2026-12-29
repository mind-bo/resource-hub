# The start of the container replica. The first time it copies the whole main database, and then it only follows.
set -e
if [ ! -d "$PGDATA" ]; then
    rm -rf "$PGDATA.new"
    until pg_basebackup -h db -U resourcehub -D "$PGDATA.new" -R; do sleep 1; done
    mv "$PGDATA.new" "$PGDATA"          # all of it, or nothing
fi
exec postgres

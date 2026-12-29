# The start of a replica. The first time it copies the whole shard that $FOLLOWS names, and then it only follows.
set -e
if [ ! -d "$PGDATA" ]; then
    rm -rf "$PGDATA.new"
    until pg_basebackup -h "$FOLLOWS" -U resourcehub -D "$PGDATA.new" -R -c fast; do sleep 1; done
    mv "$PGDATA.new" "$PGDATA"          # all of it, or nothing
fi
exec postgres

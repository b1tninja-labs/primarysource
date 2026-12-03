#!/bin/sh
# primarysource container entrypoint.
#   no args    -> `primarysource mcp` for $PRIMARYSOURCE_COLLECTIONS (space-separated), on stdio by default
#                 or, with PRIMARYSOURCE_TRANSPORT=http, one shared server on 0.0.0.0:$PRIMARYSOURCE_PORT (/mcp)
#   with args  -> exec them, e.g. `docker run --rm -v ps-data:/data IMAGE primarysource rfc sync`
# stdout is the JSON-RPC channel on stdio: this script prints nothing of its own.
set -e

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

set --
for c in ${PRIMARYSOURCE_COLLECTIONS:-rfc}; do
  set -- "$@" --collection "$c"
done

if [ "${PRIMARYSOURCE_READONLY:-}" = "1" ]; then
  set -- "$@" --read-only
fi

transport="${PRIMARYSOURCE_TRANSPORT:-stdio}"
if [ "$transport" = "http" ]; then
  # Inside the container the server must listen on every interface to be reachable through the published port.
  # Who can reach it is decided by the publish address (-p 127.0.0.1:8765:8765) and by the Host header check:
  # PRIMARYSOURCE_ALLOWED_HOSTS is a space-separated list of accepted Host values.
  for h in ${PRIMARYSOURCE_ALLOWED_HOSTS:-}; do
    set -- "$@" --allowed-host "$h"
  done
  exec primarysource mcp "$@" --transport http --host 0.0.0.0 --port "${PRIMARYSOURCE_PORT:-8765}"
fi

exec primarysource mcp "$@" --transport "$transport"

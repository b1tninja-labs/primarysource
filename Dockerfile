# syntax=docker/dockerfile:1
# `primarysource mcp` in a container: stdio by default, one shared streamable-HTTP server on request. No document
# corpus is baked in: the library lives in a volume at /data and is fetched or mounted by the owner.
#
#   docker build -t primarysource:mcp .                      # from a checkout
#   docker run -i --rm -v ps-data:/data primarysource:mcp    # stdio, for an MCP client that spawns the command
#   docker run -d -p 127.0.0.1:8765:8765 -v ps-data:/data \
#       -e PRIMARYSOURCE_TRANSPORT=http primarysource:mcp    # shared HTTP server at http://localhost:8765/mcp
#   docker run --rm -v ps-data:/data primarysource:mcp primarysource rfc sync   # fill the volume
#
# Released images are built by .github/workflows/image.yml on a version tag and pushed to
# ghcr.io/b1tninja-labs/primarysource.
#
# Use a named volume for /data: a SQLite database on a bind mount of a Windows or macOS host folder goes through a
# file-sharing layer whose locking is slow and not dependable. Mounting a folder of your own PDFs read-only under
# /data/<collection> is fine for the collections that read the owner's own copies (iso, sae, gm, can).
#
# EXTRAS picks what is installed. The default serves the RFC series over MCP; add collections with
# --build-arg EXTRAS=mcp,rfc,itu,nist (see pyproject.toml for the extras). Compiled extras (zim) are not in the
# default image.

ARG PYTHON_IMAGE=python:3.12-slim

FROM ${PYTHON_IMAGE} AS build
ARG EXTRAS=mcp,rfc
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /src
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY primarysource/ ./primarysource/
RUN pip install --prefix=/install ".[${EXTRAS}]"

FROM ${PYTHON_IMAGE}
# The MCP Registry checks this label against the name in server.json; the source label links the GHCR package to
# the repository.
LABEL io.modelcontextprotocol.server.name="io.github.b1tninja-labs/primarysource" \
      org.opencontainers.image.source="https://github.com/b1tninja-labs/primarysource" \
      org.opencontainers.image.description="primarysource: citable primary-source libraries as an MCP server" \
      org.opencontainers.image.licenses="Apache-2.0"
RUN useradd --create-home --uid 10001 primarysource \
 && mkdir -p /data && chown primarysource:primarysource /data
COPY --from=build /install /usr/local
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/entrypoint.sh
ENV PRIMARYSOURCE_HOME=/data \
    PRIMARYSOURCE_COLLECTIONS=rfc \
    PRIMARYSOURCE_TRANSPORT=stdio \
    PRIMARYSOURCE_PORT=8765 \
    PRIMARYSOURCE_ALLOWED_HOSTS="localhost:* 127.0.0.1:*" \
    PYTHONUNBUFFERED=1
USER primarysource
VOLUME /data
EXPOSE 8765
# The composed server has no /healthz route, so the check is a TCP connect, and only in http mode: a stdio server
# has no port and is healthy while its client holds the pipe.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os,socket,sys; sys.exit(0 if os.environ.get('PRIMARYSOURCE_TRANSPORT','stdio')!='http' else socket.create_connection(('127.0.0.1',int(os.environ.get('PRIMARYSOURCE_PORT','8765'))),4).close())" || exit 1
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]

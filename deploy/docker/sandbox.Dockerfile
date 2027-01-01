# syntax=docker/dockerfile:1
# tavan-sandbox: runs candidates' code. The image carries the language runtimes (pinned, scanned, mirrored in the
# internal registry); isolation is the pod's job: RuntimeClass gVisor, deny-all NetworkPolicy, read-only root
# filesystem (ADR 0002 and docs/adr/0004-sandbox-hardening.md). The image runs as UID 10001. Only the development
# Compose namespace supervisor starts as root and drops privileges before running a submission.
ARG MIRROR=docker.io

FROM ${MIRROR}/library/node:24-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS node

FROM ${MIRROR}/library/golang:1.27.5-trixie@sha256:9e90ede802d84ae4c908cea5ebd9751386bd5c925d94e51c45b38844341e4e50 AS golang

FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv

FROM ${MIRROR}/library/python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS build
COPY --from=uv /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY apps ./apps
COPY packages/py-common ./packages/py-common
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --package tavan-sandbox --no-editable

FROM ${MIRROR}/library/python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0 AS worker
LABEL org.opencontainers.image.source="https://github.com/resana-ai/tavan" \
      org.opencontainers.image.vendor="Resana AI" \
      org.opencontainers.image.licenses="LicenseRef-Proprietary"
RUN python -m pip uninstall --yes --quiet pip \
 && install -d -m 0700 -o 10001 -g 10001 /tmp/tavan-sandbox /var/cache/tavan-sandbox/go-build
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8702
ENTRYPOINT ["python", "-m"]
CMD ["tavan_sandbox"]

# The assessment worker needs native compilers and interpreters, including
# Node's TypeScript stripping support. The builder's package managers stay out.
FROM worker AS runtime
USER 0:0
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
    default-jdk-headless=2:1.21-* \
    php-cli=2:8.4+* g++=4:14.* util-linux=2.41.* \
 && rm -rf /var/lib/apt/lists/* \
 && ln -s /usr/local/go/bin/go /usr/local/bin/go \
 && ln -s /usr/local/go/bin/gofmt /usr/local/bin/gofmt
COPY --from=golang /usr/local/go /usr/local/go
ENV GOTOOLCHAIN=local
COPY --from=node /usr/local/bin/node /usr/local/bin/node
USER 10001:10001

# syntax=docker/dockerfile:1

FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e AS base

LABEL org.opencontainers.image.source=https://github.com/Kamil-Kochanczyk/untitled-python-project-1
LABEL org.opencontainers.image.description="FastAPI app image (upp1)"
LABEL org.opencontainers.image.licenses=MIT

# copy uv without installing it into the final image
# uv can be found in GHCR (GitHub Container Registry), in the packages tab
COPY --from=ghcr.io/astral-sh/uv:0.12.8@sha256:d1cbaeadc234fe19c0d93daabcf5e98738cd93c6d1dd4918ef6aa30735feb23a /uv /uvx /usr/local/bin/

# config:
# - compile bytecode (.pyc) upon installation instead of upon the first run (speeds up initial run)
# - perform a full, physical copy of installed packages from uv's global cache into Python's virtual environment (by default, hardlink or reflink mechanism is used)
# - point to the venv directory to setup default, active venv inside the project
# - add the venv directory to the beginning of the PATH env var to use venv's Python and venv's packages by default
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    VIRTUAL_ENV=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock ./

FROM base AS devbuilder

# make sure "uv sync" doesn't change uv.lock with "uv lock"
# also make sure that it only installs third-party dependencies into venv and doesn't install the project itself
# this is because your project itself can also be a package and uv can also install it into venv
# if you installed the project itself in this step with all third-party dependencies,
# the smallest changes to the source code of your project would invalidate this layer in the cache
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --frozen --no-install-project

COPY ./ ./

# now we can install only the project itself into the already created venv, without third-party dependencies
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --frozen

FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e AS devruntime

# config:
# - point to the venv directory to setup default, active venv inside the project
# - add the venv directory to the beginning of the PATH env var to use venv's Python and venv's packages by default
# - (not used for now) add "/app/src" to "sys.path" (list of paths to search for modules during imports) to provide clean imports ("import module" instead of "import src.module")
# - don't create .pyc (bytecode) files on the import of modules (containers don't persist data, so storing .pyc would be the waste of disk space)
# - force stdout and stderr to write to Docker's logs immediately in real-time, i.e. without buffering (prevents delayed or missing log output during crashes)
ENV VIRTUAL_ENV=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    # PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# copy the ready venv and the ready Python modules (alembic needs pyproject.toml for script location)
COPY --from=devbuilder /app/.venv/ ./.venv/
COPY --from=devbuilder /app/src/ ./src/
COPY --from=devbuilder /app/tests/ ./tests/
COPY --from=devbuilder /app/noxfile.py ./noxfile.py
COPY --from=devbuilder /app/alembic/ ./alembic/
COPY --from=devbuilder /app/alembic.ini ./alembic.ini
COPY --from=devbuilder /app/pyproject.toml ./pyproject.toml

CMD ["uvicorn", "untitled_python_project_1.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS prodbuilder

RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --frozen --no-dev --no-install-project

COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./alembic.ini
COPY README.md ./README.md
COPY LICENSE ./LICENSE

RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    uv sync --frozen --no-dev

FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e AS prodruntime

ENV VIRTUAL_ENV=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    # PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# create a non-privileged group (no special permissions, just a blank entry in the list of GIDs)
# create a non-privileged user (no special permissions, no home directory, disable login to prevent the possiblity of running arbitrary commands from the shell)
RUN groupadd -g 10001 appusergroup && \
    useradd -u 10001 -g appusergroup -s /sbin/nologin --no-create-home appuser

COPY --from=prodbuilder --chown=appuser:appusergroup /app/.venv/ ./.venv/
COPY --from=prodbuilder --chown=appuser:appusergroup /app/src/ ./src/
COPY --from=prodbuilder --chown=appuser:appusergroup /app/alembic/ ./alembic/
COPY --from=prodbuilder --chown=appuser:appusergroup /app/alembic.ini ./alembic.ini
COPY --from=prodbuilder --chown=appuser:appusergroup /app/pyproject.toml ./pyproject.toml

USER appuser:appusergroup

EXPOSE 8000

CMD ["uvicorn", "untitled_python_project_1.main:app", "--host", "0.0.0.0", "--port", "8000"]

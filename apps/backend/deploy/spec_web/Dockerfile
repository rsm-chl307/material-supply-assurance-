# SPEC review service for the website (stage 30). The build context is made by stage.sh.
FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PORT=8080 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY repo/ ./
RUN cd apps/backend && uv sync --frozen --no-dev --no-cache --compile-bytecode && rm /usr/local/bin/uv
COPY samples/ /srv/samples/
# The kill switch is part of the image: a paid call needs a deliberate change of the service.
ENV MSA_LLM_KILL_SWITCH=1 \
    MSA_SPEC_WEB_ROOT=/tmp/visitors \
    MSA_SPEC_WEB_REGISTER_FILE=/srv/samples/ctq_register.json \
    MSA_SPEC_WEB_SAMPLES_DIR=/srv/samples \
    MSA_SPEC_AI_LEDGER=/tmp/ai-ledger.sqlite3
RUN useradd --create-home appuser
USER appuser
WORKDIR /srv/apps/backend
CMD ["sh", "-c", "exec .venv/bin/uvicorn --factory msa_backend.spec_web:create_app --host 0.0.0.0 --port ${PORT} --no-access-log"]

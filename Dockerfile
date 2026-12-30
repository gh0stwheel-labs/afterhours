FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-cache
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV TIKTOKEN_CACHE_DIR=/app/tokenizer
RUN python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"
COPY afterhours afterhours
COPY migrations migrations
COPY tests tests
COPY scripts/curves.py scripts/curves.py
COPY knowledge knowledge
COPY prompts prompts
COPY Afterhours-Agent-Kit/*.json* Afterhours-Agent-Kit/
USER 1000:1000
ENTRYPOINT ["python", "-m", "afterhours"]

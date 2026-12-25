# syntax=docker/dockerfile:1

# ---------- Etapa 1: instala as dependências com uv ----------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

RUN pip install --only-binary :all: uv==0.14.0

WORKDIR /app

# Só as dependências de produção, nas versões travadas do uv.lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-build

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY knowledge ./knowledge
COPY scripts ./scripts

# ---------- Etapa 2: imagem final, sem uv e sem ferramentas de build ----------
FROM python:3.12-slim AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

# Roda sem root
RUN groupadd --system app && useradd --system --gid app --no-create-home app

WORKDIR /app
COPY --from=builder --chown=root:root /app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/health', timeout=4)"

# Aplica as migrações e só então sobe a API: se a migração falhar, a versão nova
# não sobe e o Render mantém a anterior no ar.
# Depois atualiza a base do RAG: só chama o Gemini para trechos novos ou alterados.
# Se a ingestão falhar (Gemini fora do ar), a API sobe assim mesmo com a base anterior.
# O Render define a variável PORT; local fica na 8000.
CMD ["sh", "-c", "alembic upgrade head && (python -m scripts.ingerir_conhecimento || echo 'AVISO: ingestão da base de conhecimento falhou') && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port \"$PORT\""]

# Imagen del servicio web (ECS Fargate en prod). No incluye lambda/ ni scripts/:
# en docker compose, los servicios locales los montan como volúmenes.
FROM python:3.12.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.24 /uv /bin/uv

# El entorno virtual vive fuera de /srv para que los volúmenes locales no lo tapen.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /srv
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY app ./app

# Sin root (I04 · CA-I04.12): el código y el entorno virtual quedan de root y solo se leen.
RUN useradd --system --uid 10001 --no-create-home app
USER app

EXPOSE 8080
# Detrás del ALB, --proxy-headers toma el esquema https de X-Forwarded-Proto. Se acepta
# cualquier origen porque el grupo de seguridad solo deja entrar tráfico del ALB (invariante 5).
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]

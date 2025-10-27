FROM python:3.12-slim

# Install build tools and curl for uv install
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ curl && \
    rm -rf /var/lib/apt/lists/*

# Install uv (fast Python package manager)
RUN curl -LsSf https://astral.sh/uv/install.sh | sh

# Ensure uv is on $PATH
ENV PATH="/root/.local/bin:$PATH"

WORKDIR /app

# Copy dependency files first for build cache
COPY pyproject.toml uv.lock ./

# Install dependencies via uv
RUN uv sync --frozen --no-dev --python-preference=only-system

# Copy full application code
COPY . .

# Expose app port
EXPOSE 8000

# Use non-root for security (optional)
RUN useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app
USER appuser

# Healthcheck route
HEALTHCHECK CMD curl --fail http://localhost:8000/ || exit 1

# Entrypoint: Run FastAPI app via uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

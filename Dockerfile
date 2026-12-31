FROM python:3.11-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Install dependencies first (layer cached until pyproject.toml/uv.lock change)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen

# Add venv to PATH so uvicorn/pytest are available directly
ENV PATH="/app/.venv/bin:$PATH"

# Copy full source (overridden by bind mounts in docker-compose for dev)
COPY . .

EXPOSE 8000

# --reload watches mounted source dirs for changes and restarts automatically
CMD ["uvicorn", "delivery.dashboard:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--reload"]

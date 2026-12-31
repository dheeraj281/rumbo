.PHONY: run stop logs shell test build

# Start the app — builds image, inits DB (via lifespan), serves on http://localhost:8000
run:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo ""; \
		echo "  .env created from .env.example"; \
		echo "  Add your RUMBO_SECRET_KEY, APIDIRECT_API_KEY, and OPENAI_API_KEY"; \
		echo "  then run 'make run' again"; \
		echo ""; \
		exit 1; \
	fi
	@mkdir -p data
	docker compose up --build

# Stop and remove containers (data/ is on the host, nothing is lost)
stop:
	docker compose down

# Tail logs from the running container
logs:
	docker compose logs -f

# Open a shell inside the running container
shell:
	docker compose exec app bash

# Run the full test suite inside the container
test:
	docker compose exec app pytest tests/ -v

# Build the image without starting
build:
	docker compose build

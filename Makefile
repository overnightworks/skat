.PHONY: install lint wire wire-check words words-sync words-check contraction-order-check voice format test dead check run e2e e2e-durations frontend frontend-check

install:
	uv sync --all-extras

lint:
	uv run ruff check .
	uv run ruff format --check src tests scripts
	uv run pyright
	$(MAKE) wire-check
	$(MAKE) words-check
	$(MAKE) contraction-order-check

wire:
	PYTHONPATH=src uv run python scripts/generate_wire.py

wire-check:
	PYTHONPATH=src uv run python scripts/generate_wire.py --check

words:
	uv run design-catalogs

words-sync:
	uv run design-catalogs --sync

words-check:
	uv run design-catalogs --check

contraction-order-check:
	PYTHONPATH=src uv run python scripts/check_contraction_order.py

voice:
	PYTHONPATH=src uv run python scripts/record_voice.py

format:
	uv run ruff check --fix .
	uv run ruff format src tests scripts

test:
	scripts/test_stores.sh uv run pytest -m "not e2e"

e2e: frontend
	scripts/test_stores.sh probe-run uv run pytest -m e2e --output test-results

# The durations pytest-split balances the end-to-end shards by, as main's newest green CI run measured them.
# gh run download refuses to overwrite a file, so it downloads into a fresh directory and the file moves from there.
e2e-durations:
	download=$$(mktemp -d) && \
	gh run download --name e2e-durations --dir "$$download" \
		"$$(gh run list --workflow ci.yml --branch main --status success --limit 1 --json databaseId --jq '.[0].databaseId')" && \
	mv "$$download/durations.json" tests/e2e/durations.json && \
	rmdir "$$download"

dead:
	uv run vulture src/skat

frontend:
	cd frontend && pnpm install --frozen-lockfile && pnpm build

frontend-check:
	cd frontend && pnpm check && pnpm lint && pnpm test

check: lint test dead frontend-check

run: frontend
	uv run skat serve

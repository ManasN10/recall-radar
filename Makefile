.PHONY: setup verify demo load panel leakage tune evaluate page deploy destroy release-check clean-data

RUN := uv run --frozen
SLUG := recall-radar
-include .env
export

setup:
	uv sync --frozen
	@if [ -x .git/hooks/commit-msg ]; then echo "hooks present"; fi

verify:
	$(RUN) ruff format --check .
	$(RUN) ruff check .
	$(RUN) mypy
	$(RUN) pytest -q
	$(RUN) python -m radar.demo > /dev/null

demo:
	@$(RUN) python -m radar.demo

load:
	$(RUN) python -m radar.download
	$(RUN) python -m radar.load
	$(RUN) python -m radar.gate

panel:
	$(RUN) python -m radar.panel

leakage:
	$(RUN) python -m radar.leakage

evaluate:
	$(RUN) python -m radar.evaluate $(if $(filter 1,$(FINAL)),final,tune)

page:
	$(RUN) python -m radar.cases
	$(RUN) python -m radar.site

deploy:
	./infra/deploy.sh

destroy:
	az group delete --subscription "$(AZURE_SUBSCRIPTION_ID)" --name $(SLUG)

release-check:
	./infra/release_check.sh

clean-data:
	@du -sh data 2>/dev/null || echo "nothing to delete"
	@printf "Delete data/? Results and fixtures stay. [y/N] " && read answer && [ "$$answer" = y ] && rm -rf data

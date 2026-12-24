# SolidarityNode developer commands. Run `make help` for the list.
#
# Container engine: Podman by default, Docker supported. Override from the environment:
#   CONTAINER_ENGINE=docker COMPOSE="docker compose" make up
# Never hard-code an engine elsewhere; use these variables.

# This file, captured before any include (.env) adds to MAKEFILE_LIST; `help` reads only it (#19).
# lastword, not firstword: files in MAKEFILES are read before this one.
THIS_MAKEFILE := $(lastword $(MAKEFILE_LIST))

CONTAINER_ENGINE ?= podman
COMPOSE ?= podman compose
UV ?= uv
PNPM ?= pnpm

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

UV_RUN := $(UV) run --frozen

# Host ports and other values from .env (if present), with the same defaults as compose.yaml.
# APP_ENV from the shell wins over .env, as it does for compose, so check-config validates
# what compose will actually start.
SHELL_APP_ENV := $(APP_ENV)
-include .env
ifneq ($(SHELL_APP_ENV),)
APP_ENV := $(SHELL_APP_ENV)
endif
BACKEND_HOST_PORT ?= 8000
FRONTEND_HOST_PORT ?= 8080
MAILPIT_HOST_PORT ?= 8025
APP_ENV ?= development
export APP_ENV

# Build identity shown by /version and the frontend footer.
GIT_COMMIT ?= $(shell git rev-parse --short=12 HEAD 2>/dev/null || echo unknown)$(shell git diff --quiet HEAD 2>/dev/null || echo -dirty)
export GIT_COMMIT

FRONTEND_URL := http://127.0.0.1:$(FRONTEND_HOST_PORT)
BACKEND_URL := http://127.0.0.1:$(BACKEND_HOST_PORT)
MAILPIT_URL := http://127.0.0.1:$(MAILPIT_HOST_PORT)

.PHONY: help check-tools check-engine env check-config setup setup-core setup-backend setup-frontend \
        lint lint-repo lint-make-help lint-core lint-backend lint-frontend \
        test test-core test-backend test-frontend \
        fmt stop up down logs ps wait db-shell seed reset uat images licenses labels next-issue progress progress-page sync-status refs refs-doi clean distclean \
        test-db test-e2e e2e-setup import-package activate-version create-admin login-link hub-login-link uat-muni-login-link schemas \
        clear-login-locks expire-samples version version-sync docs docs-setup docs-build docs-generate docs-check docs-stamp docs-links \
        deps-report deps-report-check hub-up hub-down hub-seed hub-register-source hub-export-package \
        uat-hub hub-link-network uat-screenshots uat-screenshots-01 uat-screenshots-02 \
        compress-screenshots uat-video local-up local-down

help: ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(THIS_MAKEFILE) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# --- Setup -------------------------------------------------------------------------------

check-tools: ## Check that uv, node and pnpm are on PATH
	@missing=""; \
	for tool in $(UV) node $(PNPM); do command -v "$$tool" >/dev/null 2>&1 || missing="$$missing $$tool"; done; \
	if [ -n "$$missing" ]; then \
	  echo "Missing required tools:$$missing" >&2; \
	  echo "Install them (see CONTRIBUTING.md, Setup) and make sure they are on PATH," >&2; \
	  echo "for example by opening a new login shell." >&2; \
	  exit 1; \
	fi

check-engine:
	@command -v $(CONTAINER_ENGINE) >/dev/null 2>&1 || { \
	  echo "Container engine '$(CONTAINER_ENGINE)' not found. Install it or set CONTAINER_ENGINE and COMPOSE." >&2; exit 1; }
	@$(COMPOSE) version >/dev/null 2>&1 || { \
	  echo "Compose command '$(COMPOSE)' does not work. Install it or set COMPOSE." >&2; exit 1; }

setup: check-tools env setup-core setup-backend setup-frontend ## Install all dependencies (locked)

env: ## Create .env from .env.example if missing; warn about missing keys
	@scripts/ensure-env.sh .env.example .env

check-config: check-engine ## Validate backend settings in a one-off container (e.g. APP_ENV=production)
	@$(COMPOSE) run --rm --no-deps -e APP_ENV=$(APP_ENV) backend \
	  python -m solidaritynode_backend.cli check-config

setup-core:
	cd core && $(UV) sync --locked

setup-backend:
	cd backend && $(UV) sync --locked

setup-frontend:
	cd frontend && $(PNPM) install --frozen-lockfile

# --- Lint and type check -----------------------------------------------------------------

lint: lint-core lint-backend lint-frontend lint-repo lint-make-help ## ruff, mypy, eslint, prettier, tsc, version, generated docs, make help

lint-repo:
	python3 scripts/version.py check
	python3 scripts/docs_indexes.py --check
	python3 scripts/docs_i18n.py --check
	python3 scripts/check_specs_source.py
	python3 scripts/next_issue.py --self-test
	python3 scripts/sync_blocked_status.py --self-test
	python3 scripts/references.py --self-test
	python3 scripts/check_paper_revisions.py --self-test
	python3 scripts/check_news.py --self-test
	python3 scripts/progress.py --self-test
	python3 scripts/kintsugi_checks.py --self-test
	python3 scripts/references.py --check

# `make help` must list target names even when MAKEFILE_LIST holds a second file, as it does
# when .env exists (#19). MAKEFILES adds /dev/null so CI, which has no .env, catches it too.
lint-make-help:
	@esc=$$'\e'; \
	out="$$(MAKEFILES=/dev/null $(MAKE) --no-print-directory -f $(THIS_MAKEFILE) help | sed "s/$${esc}\[[0-9;]*m//g")"; \
	if [ -z "$$out" ]; then echo "make help printed nothing" >&2; exit 1; fi; \
	if grep -E '^[[:space:]]*Makefile' <<<"$$out" >&2; then \
	  echo "make help prints file names instead of target names (#19)" >&2; exit 1; fi; \
	if ! grep -qE '^[[:space:]]*help[[:space:]]' <<<"$$out"; then \
	  echo "make help does not list the help target by name (#19)" >&2; exit 1; fi

lint-core:
	cd core && $(UV_RUN) ruff check . && $(UV_RUN) ruff format --check . && $(UV_RUN) mypy

lint-backend:
	cd backend && $(UV_RUN) ruff check . && $(UV_RUN) ruff format --check . && $(UV_RUN) mypy

lint-frontend:
	cd frontend && $(PNPM) run lint && $(PNPM) run typecheck

# --- Tests ---------------------------------------------------------------------------------

# `make test` is fast and needs no container engine: unit and integration tests only. The
# end-to-end test runs with `make test-e2e` and in CI.
test: test-core test-backend test-frontend ## Unit and integration tests (backend needs PostGIS: make test-db)

test-core:
	cd core && $(UV_RUN) pytest

# Backend tests need PostGIS: they create and drop a throw-away database on the server given by
# SOLIDARITYNODE_TEST_DATABASE_URL (default: the compose `db` service on 127.0.0.1:5432, as left
# running by `make up` or `make test-db`). `make test-backend` does not start containers.
test-db: ## Start the database used by the backend tests (skipped if SOLIDARITYNODE_TEST_DATABASE_URL is set)
	@if [ -z "$${SOLIDARITYNODE_TEST_DATABASE_URL:-}" ]; then \
	  $(MAKE) --no-print-directory check-engine && $(COMPOSE) up -d db && \
	  for i in $$(seq 1 60); do \
	    $(COMPOSE) exec -T db sh -c 'pg_isready -q -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"' && exit 0; sleep 1; \
	  done; echo "Database not ready." >&2; exit 1; \
	fi

test-backend:
	cd backend && $(UV_RUN) pytest

test-frontend:
	cd frontend && $(PNPM) run test

# Development only (ADR 0014 Part A, decision 27): the hub's frontend joins a network shared with
# the municipal installations of uat-hub and test-e2e, reachable there as $(HUB_LINK_HOST); the
# municipal worker uses the development installation token $(HUB_LINK_DEV_TOKEN), which the hub
# registers with `hub-dev-installation`. Real installations get their token on the hub's
# Installations screen and reach the hub over https.
HUB_LINK_NETWORK ?= solidaritynode-hub-link
HUB_LINK_HOST ?= sn-hub
export HUB_LINK_NETWORK HUB_LINK_HOST
# sn_inst_<installation id>_<secret> (ADR 0014 A2): the hub registers the installation with this id.
HUB_LINK_DEV_TOKEN ?= sn_inst_00000000-0000-4000-8000-00000000d0e1_development-only-not-a-secret
HUB_LINK_HUB_FILES := -f compose.yaml -f compose.hub-link.hub.yaml
HUB_LINK_MUNI_FILES := -f compose.yaml -f compose.hub-link.municipality.yaml

# The end-to-end test runs in its own throw-away stacks (compose projects $(E2E_PROJECT), a
# municipal installation seeded with demo package 1.0.0, and $(E2E_HUB_PROJECT), a hub with the
# synthetic national sources registered; their own volumes and ports), so it never touches your
# local data; both stacks are removed afterwards. Playwright runs in its official image (browsers and
# system libraries included) on the host network. E2E_LOCAL=1 uses a host browser instead
# (`make e2e-setup` once).
PLAYWRIGHT_IMAGE ?= mcr.microsoft.com/playwright:v1.66.1-noble
# The automated walks sign in a user right after the welcome e-mail an administrator sent them,
# so no wait between sign-in e-mails there; backend/tests check the sending limits (ADR 0023).
WALK_SIGN_IN := SOLIDARITYNODE_SIGN_IN_RESEND_SECONDS=0
E2E_PROJECT ?= solidaritynode-e2e
E2E_FRONTEND_PORT ?= 18080
E2E_BACKEND_PORT ?= 18000
E2E_DB_PORT ?= 15432
E2E_LINK_NETWORK ?= solidaritynode-e2e-hub-link
E2E_COMPOSE := $(COMPOSE) -p $(E2E_PROJECT) $(HUB_LINK_MUNI_FILES)
E2E_URL := http://127.0.0.1:$(E2E_FRONTEND_PORT)
E2E_HUB_PROJECT ?= solidaritynode-e2e-hub
E2E_HUB_FRONTEND_PORT ?= 18180
E2E_HUB_BACKEND_PORT ?= 18100
E2E_HUB_DB_PORT ?= 15433
E2E_HUB_COMPOSE := $(COMPOSE) -p $(E2E_HUB_PROJECT) $(HUB_LINK_HUB_FILES)
E2E_HUB_URL := http://127.0.0.1:$(E2E_HUB_FRONTEND_PORT)
E2E_MAIL_PORT ?= 18025
E2E_HUB_MAIL_PORT ?= 18125
E2E_HUB_ENV := DEPLOYMENT_MODE=hub FRONTEND_HOST_PORT=$(E2E_HUB_FRONTEND_PORT) \
  BACKEND_HOST_PORT=$(E2E_HUB_BACKEND_PORT) DB_HOST_PORT=$(E2E_HUB_DB_PORT) \
  HUB_LINK_NETWORK=$(E2E_LINK_NETWORK) MAILPIT_HOST_PORT=$(E2E_HUB_MAIL_PORT) \
  SOLIDARITYNODE_PUBLIC_URL=$(E2E_HUB_URL) $(WALK_SIGN_IN)
# The e2e municipal installation is connected to the e2e hub (development token, 10 s sync).
E2E_MUNI_ENV := FRONTEND_HOST_PORT=$(E2E_FRONTEND_PORT) BACKEND_HOST_PORT=$(E2E_BACKEND_PORT) \
  DB_HOST_PORT=$(E2E_DB_PORT) HUB_LINK_NETWORK=$(E2E_LINK_NETWORK) \
  MAILPIT_HOST_PORT=$(E2E_MAIL_PORT) SOLIDARITYNODE_PUBLIC_URL=$(E2E_URL) $(WALK_SIGN_IN) \
  SOLIDARITYNODE_HUB_URL=http://$(HUB_LINK_HOST):8080/api \
  SOLIDARITYNODE_HUB_TOKEN=$(HUB_LINK_DEV_TOKEN) SOLIDARITYNODE_HUB_SYNC_SECONDS=10

e2e-setup: ## Install the Playwright browser on the host (only for E2E_LOCAL=1)
	cd frontend && $(PNPM) exec playwright install chromium

test-e2e: check-engine ## End-to-end tests (Playwright) in throw-away stacks (municipality and hub)
	@$(MAKE) --no-print-directory hub-link-network HUB_LINK_NETWORK=$(E2E_LINK_NETWORK)
	$(E2E_MUNI_ENV) $(E2E_COMPOSE) down --volumes >/dev/null 2>&1 || true
	$(E2E_HUB_ENV) $(E2E_HUB_COMPOSE) down --volumes >/dev/null 2>&1 || true
	@status=0; \
	$(MAKE) --no-print-directory up wait seed COMPOSE="$(E2E_COMPOSE)" $(E2E_MUNI_ENV) || status=$$?; \
	if [ $$status -eq 0 ]; then \
	  $(MAKE) --no-print-directory up wait hub-seed COMPOSE="$(E2E_HUB_COMPOSE)" $(E2E_HUB_ENV) || status=$$?; \
	fi; \
	if [ $$status -eq 0 ]; then \
	  $(E2E_HUB_ENV) $(E2E_HUB_COMPOSE) exec -T -e SOLIDARITYNODE_DEV_INSTALLATION_TOKEN=$(HUB_LINK_DEV_TOKEN) \
	    backend python -m solidaritynode_backend.cli hub-dev-installation "E2E municipal installation" \
	    study-area-a || status=$$?; \
	fi; \
	if [ $$status -eq 0 ]; then \
	  if [ "$(E2E_LOCAL)" = "1" ]; then \
	    (cd frontend && E2E_BASE_URL=$(E2E_URL) E2E_HUB_URL=$(E2E_HUB_URL) \
	      E2E_MAIL_URL=http://127.0.0.1:$(E2E_MAIL_PORT) E2E_HUB_MAIL_URL=http://127.0.0.1:$(E2E_HUB_MAIL_PORT) \
	      $(PNPM) run test:e2e) || status=$$?; \
	  else \
	    $(CONTAINER_ENGINE) run --rm --network host -v "$(CURDIR)/frontend:/work:Z" \
	      -v "$(CURDIR)/data/synthetic/demo/hub:/hub-demo:ro,Z" -w /work \
	      -e E2E_BASE_URL=$(E2E_URL) -e E2E_HUB_URL=$(E2E_HUB_URL) -e E2E_HUB_DEMO=/hub-demo \
	      -e E2E_MAIL_URL=http://127.0.0.1:$(E2E_MAIL_PORT) \
	      -e E2E_HUB_MAIL_URL=http://127.0.0.1:$(E2E_HUB_MAIL_PORT) \
	      $(PLAYWRIGHT_IMAGE) npx playwright test || status=$$?; \
	  fi; \
	fi; \
	$(E2E_MUNI_ENV) $(E2E_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	$(E2E_HUB_ENV) $(E2E_HUB_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	$(CONTAINER_ENGINE) network rm $(E2E_LINK_NETWORK) >/dev/null 2>&1 || true; \
	exit $$status

# User-guide screenshots: the walks of UAT 01 (issue #12, frontend/e2e/uat-01.shots.ts) and UAT 02
# (issue #30, frontend/e2e/uat-02.shots.ts), each on fresh, throw-away stacks per language (their
# own compose projects, volumes, ports and hub-link network, removed afterwards), once with the
# UI in English and once in Greek. They never touch the stacks of `make up`, `make uat-hub` or
# `make test-e2e`. Playwright runs in its official image so fonts are the same on every machine;
# the basemap is blank by default, so no map tiles are fetched and maps look the same on every
# run (SHOTS_BASEMAP=osm shows OpenStreetMap tiles, which need internet). Each walk writes
# <folder>/NN-name.png and <folder>/el/NN-name.png, compressed losslessly (compress-screenshots).
# SHOTS_LANGS=el regenerates one language only.
SHOTS_LANGS ?= en el
SHOTS_BASEMAP ?= blank
SHOTS_ROOT := docs/uat/screenshots
# The build commit, ignoring the screenshots and the video themselves: regenerating them twice in
# a row does not mark the second build (and its run pages) "-dirty".
SHOTS_GIT_COMMIT := $(shell git rev-parse --short=12 HEAD 2>/dev/null || echo unknown)$(shell git diff --quiet HEAD -- . ':!$(SHOTS_ROOT)' ':!docs/assets/video' 2>/dev/null || echo -dirty)
# UAT 01: one municipal installation seeded with demo package 1.0.0.
SHOTS_PROJECT ?= solidaritynode-shots
SHOTS_FRONTEND_PORT ?= 18280
SHOTS_BACKEND_PORT ?= 18200
SHOTS_DB_PORT ?= 15434
SHOTS_DIR := $(SHOTS_ROOT)/01-platform
SHOTS_COMPOSE := $(COMPOSE) -p $(SHOTS_PROJECT) -f compose.yaml
SHOTS_MAIL_PORT ?= 18225
SHOTS_ENV := FRONTEND_HOST_PORT=$(SHOTS_FRONTEND_PORT) BACKEND_HOST_PORT=$(SHOTS_BACKEND_PORT) \
  DB_HOST_PORT=$(SHOTS_DB_PORT) SOLIDARITYNODE_BASEMAP=$(SHOTS_BASEMAP) \
  MAILPIT_HOST_PORT=$(SHOTS_MAIL_PORT) SOLIDARITYNODE_PUBLIC_URL=http://127.0.0.1:$(SHOTS_FRONTEND_PORT) \
  $(WALK_SIGN_IN)
# UAT 02: a hub with the synthetic sources registered and an empty municipal installation
# connected to it (development token, 10 s sync), as `make uat-hub` sets them up.
SHOTS_HUB_PROJECT ?= solidaritynode-shots-hub
SHOTS_HUB_FRONTEND_PORT ?= 18380
SHOTS_HUB_BACKEND_PORT ?= 18300
SHOTS_HUB_DB_PORT ?= 15436
SHOTS_MUNI_PROJECT ?= solidaritynode-shots-municipality
SHOTS_MUNI_FRONTEND_PORT ?= 18480
SHOTS_MUNI_BACKEND_PORT ?= 18400
SHOTS_MUNI_DB_PORT ?= 15437
SHOTS_LINK_NETWORK ?= solidaritynode-shots-hub-link
SHOTS_HUB_DIR := $(SHOTS_ROOT)/02-hub-onboarding
SHOTS_HUB_COMPOSE := $(COMPOSE) -p $(SHOTS_HUB_PROJECT) $(HUB_LINK_HUB_FILES)
SHOTS_MUNI_COMPOSE := $(COMPOSE) -p $(SHOTS_MUNI_PROJECT) $(HUB_LINK_MUNI_FILES)
SHOTS_HUB_MAIL_PORT ?= 18325
SHOTS_MUNI_MAIL_PORT ?= 18425
SHOTS_HUB_ENV := DEPLOYMENT_MODE=hub FRONTEND_HOST_PORT=$(SHOTS_HUB_FRONTEND_PORT) \
  BACKEND_HOST_PORT=$(SHOTS_HUB_BACKEND_PORT) DB_HOST_PORT=$(SHOTS_HUB_DB_PORT) \
  HUB_LINK_NETWORK=$(SHOTS_LINK_NETWORK) SOLIDARITYNODE_BASEMAP=$(SHOTS_BASEMAP) \
  MAILPIT_HOST_PORT=$(SHOTS_HUB_MAIL_PORT) $(WALK_SIGN_IN) \
  SOLIDARITYNODE_PUBLIC_URL=http://127.0.0.1:$(SHOTS_HUB_FRONTEND_PORT)
SHOTS_MUNI_ENV := DEPLOYMENT_MODE=municipality FRONTEND_HOST_PORT=$(SHOTS_MUNI_FRONTEND_PORT) \
  BACKEND_HOST_PORT=$(SHOTS_MUNI_BACKEND_PORT) DB_HOST_PORT=$(SHOTS_MUNI_DB_PORT) \
  HUB_LINK_NETWORK=$(SHOTS_LINK_NETWORK) SOLIDARITYNODE_BASEMAP=$(SHOTS_BASEMAP) \
  MAILPIT_HOST_PORT=$(SHOTS_MUNI_MAIL_PORT) $(WALK_SIGN_IN) \
  SOLIDARITYNODE_PUBLIC_URL=http://127.0.0.1:$(SHOTS_MUNI_FRONTEND_PORT) \
  SOLIDARITYNODE_HUB_URL=http://$(HUB_LINK_HOST):8080/api \
  SOLIDARITYNODE_HUB_TOKEN=$(HUB_LINK_DEV_TOKEN) SOLIDARITYNODE_HUB_SYNC_SECONDS=10
SHOTS_PLAYWRIGHT := $(CONTAINER_ENGINE) run --rm --network host -v "$(CURDIR)/frontend:/work:Z" -w /work

uat-screenshots: uat-screenshots-01 uat-screenshots-02 ## Regenerate every user-guide screenshot (UAT 01 and 02, English and Greek) on throw-away stacks

uat-screenshots-01: check-engine ## Regenerate the UAT 01 (platform) screenshots on a throw-away stack
	@status=0; \
	for lang in $(SHOTS_LANGS); do \
	  echo "== UAT 01 screenshots ($$lang) on a fresh stack ($(SHOTS_PROJECT))"; \
	  $(SHOTS_ENV) $(SHOTS_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	  $(MAKE) --no-print-directory up wait seed COMPOSE="$(SHOTS_COMPOSE)" $(SHOTS_ENV) \
	    GIT_COMMIT=$(SHOTS_GIT_COMMIT) || status=$$?; \
	  if [ $$status -eq 0 ]; then \
	    $(SHOTS_PLAYWRIGHT) -v "$(CURDIR)/$(SHOTS_DIR):/shots:Z" \
	      -e SHOTS_BASE_URL=http://127.0.0.1:$(SHOTS_FRONTEND_PORT) -e SHOTS_OUT=/shots -e SHOTS_LANG=$$lang \
	      -e SHOTS_MAIL_URL=http://127.0.0.1:$(SHOTS_MAIL_PORT) \
	      $(PLAYWRIGHT_IMAGE) npx playwright test --config playwright.screenshots.config.ts --trace off \
	      uat-01.shots.ts || status=$$?; \
	  fi; \
	  $(SHOTS_ENV) $(SHOTS_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	  [ $$status -eq 0 ] || break; \
	done; \
	if [ $$status -eq 0 ]; then \
	  $(MAKE) --no-print-directory compress-screenshots SCREENSHOTS_DIR=$(SHOTS_DIR) || status=$$?; \
	fi; \
	[ $$status -eq 0 ] && echo "Screenshots written to $(SHOTS_DIR) and $(SHOTS_DIR)/el."; \
	exit $$status

# The platform video (#143): the walk e2e/uat-01.video.ts on a fresh stack seeded with demo
# package 1.0.0, recorded by Playwright, then re-encoded (VP9, with the ffmpeg build that ships
# with Playwright) to docs/assets/video/walkthrough-<lang>.webm; its subtitles are the WebVTT
# file next to it. The opening card shows VERSION and the date-released of CITATION.cff.
# English and Greek by default (#250); VIDEO_LANGS=el regenerates one language only. The raw
# recording goes to .video-out (ignored by git, overwritten on every run).
VIDEO_LANGS ?= en el
VIDEO_DIR := docs/assets/video
VIDEO_TMP := $(CURDIR)/.video-out
VIDEO_VERSION := $(shell cat VERSION 2>/dev/null)
VIDEO_RELEASED := $(shell sed -n 's/^date-released: *//p' CITATION.cff 2>/dev/null)
VIDEO_FFMPEG := f=$$(ls /ms-playwright/ffmpeg-*/ffmpeg-linux); "$$f" -y -loglevel error
VIDEO_ENCODE := -c:v libvpx-vp9 -b:v 0 -crf 38 -deadline good -cpu-used 4 -an -pix_fmt yuv420p

uat-video: check-engine ## Regenerate the walk-through video and its subtitles (UAT 01) on a throw-away stack
	@status=0; mkdir -p "$(VIDEO_DIR)" "$(VIDEO_TMP)"; \
	for lang in $(VIDEO_LANGS); do \
	  echo "== UAT 01 video ($$lang) on a fresh stack ($(SHOTS_PROJECT))"; \
	  $(SHOTS_ENV) $(SHOTS_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	  $(MAKE) --no-print-directory up wait seed COMPOSE="$(SHOTS_COMPOSE)" $(SHOTS_ENV) \
	    GIT_COMMIT=$(SHOTS_GIT_COMMIT) || status=$$?; \
	  if [ $$status -eq 0 ]; then \
	    $(SHOTS_PLAYWRIGHT) -v "$(VIDEO_TMP):/video:Z" \
	      -e SHOTS_BASE_URL=http://127.0.0.1:$(SHOTS_FRONTEND_PORT) -e SHOTS_OUT=/video -e SHOTS_LANG=$$lang \
	      -e SHOTS_MAIL_URL=http://127.0.0.1:$(SHOTS_MAIL_PORT) \
	      -e SHOTS_VERSION=$(VIDEO_VERSION) -e SHOTS_RELEASED=$(VIDEO_RELEASED) \
	      $(PLAYWRIGHT_IMAGE) npx playwright test --config playwright.video.config.ts --trace off \
	      uat-01.video.ts || status=$$?; \
	  fi; \
	  $(SHOTS_ENV) $(SHOTS_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	  if [ $$status -eq 0 ]; then \
	    $(CONTAINER_ENGINE) run --rm -v "$(VIDEO_TMP):/video:Z" $(PLAYWRIGHT_IMAGE) sh -c \
	      '$(VIDEO_FFMPEG) -i /video/walkthrough-'$$lang'.raw.webm $(VIDEO_ENCODE) /video/walkthrough-'$$lang'.webm' \
	      || status=$$?; \
	  fi; \
	  if [ $$status -eq 0 ]; then \
	    cp "$(VIDEO_TMP)/walkthrough-$$lang.webm" "$(VIDEO_TMP)/walkthrough-$$lang.vtt" "$(VIDEO_DIR)/" || status=$$?; \
	  fi; \
	  [ $$status -eq 0 ] || break; \
	done; \
	[ $$status -eq 0 ] && { echo "Video written to $(VIDEO_DIR):"; ls -l "$(VIDEO_DIR)"; }; \
	exit $$status

uat-screenshots-02: check-engine ## Regenerate the UAT 02 (hub) screenshots on a throw-away hub and municipal installation
	@status=0; \
	down() { \
	  $(SHOTS_HUB_ENV) $(SHOTS_HUB_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	  $(SHOTS_MUNI_ENV) $(SHOTS_MUNI_COMPOSE) down --volumes >/dev/null 2>&1 || true; \
	}; \
	for lang in $(SHOTS_LANGS); do \
	  echo "== UAT 02 screenshots ($$lang) on fresh stacks ($(SHOTS_HUB_PROJECT), $(SHOTS_MUNI_PROJECT))"; \
	  down; \
	  $(MAKE) --no-print-directory hub-link-network HUB_LINK_NETWORK=$(SHOTS_LINK_NETWORK) || status=$$?; \
	  if [ $$status -eq 0 ]; then \
	    $(MAKE) --no-print-directory up wait hub-seed COMPOSE="$(SHOTS_HUB_COMPOSE)" $(SHOTS_HUB_ENV) \
	      GIT_COMMIT=$(SHOTS_GIT_COMMIT) || status=$$?; \
	  fi; \
	  if [ $$status -eq 0 ]; then \
	    $(SHOTS_HUB_ENV) $(SHOTS_HUB_COMPOSE) exec -T -e SOLIDARITYNODE_DEV_INSTALLATION_TOKEN=$(HUB_LINK_DEV_TOKEN) \
	      backend python -m solidaritynode_backend.cli hub-dev-installation "$(UAT_INSTALLATION)" \
	      study-area-a || status=$$?; \
	  fi; \
	  if [ $$status -eq 0 ]; then \
	    $(MAKE) --no-print-directory up wait COMPOSE="$(SHOTS_MUNI_COMPOSE)" $(SHOTS_MUNI_ENV) \
	      GIT_COMMIT=$(SHOTS_GIT_COMMIT) || status=$$?; \
	  fi; \
	  if [ $$status -eq 0 ]; then \
	    $(SHOTS_MUNI_ENV) $(SHOTS_MUNI_COMPOSE) exec -T backend \
	      python -m solidaritynode_backend.cli seed-demo-users || status=$$?; \
	  fi; \
	  if [ $$status -eq 0 ]; then \
	    $(SHOTS_PLAYWRIGHT) -v "$(CURDIR)/$(SHOTS_HUB_DIR):/shots:Z" \
	      -v "$(CURDIR)/data/synthetic/demo/hub:/hub-demo:ro,Z" \
	      -e SHOTS_HUB_URL=http://127.0.0.1:$(SHOTS_HUB_FRONTEND_PORT) \
	      -e SHOTS_MUNI_URL=http://127.0.0.1:$(SHOTS_MUNI_FRONTEND_PORT) -e SHOTS_HUB_DEMO=/hub-demo \
	      -e SHOTS_HUB_MAIL_URL=http://127.0.0.1:$(SHOTS_HUB_MAIL_PORT) \
	      -e SHOTS_MUNI_MAIL_URL=http://127.0.0.1:$(SHOTS_MUNI_MAIL_PORT) \
	      -e SHOTS_OUT=/shots -e SHOTS_LANG=$$lang \
	      $(PLAYWRIGHT_IMAGE) npx playwright test --config playwright.screenshots.config.ts --trace off \
	      uat-02.shots.ts || status=$$?; \
	  fi; \
	  down; \
	  $(CONTAINER_ENGINE) network rm $(SHOTS_LINK_NETWORK) >/dev/null 2>&1 || true; \
	  [ $$status -eq 0 ] || break; \
	done; \
	if [ $$status -eq 0 ]; then \
	  $(MAKE) --no-print-directory compress-screenshots SCREENSHOTS_DIR=$(SHOTS_HUB_DIR) || status=$$?; \
	fi; \
	[ $$status -eq 0 ] && echo "Screenshots written to $(SHOTS_HUB_DIR) and $(SHOTS_HUB_DIR)/el."; \
	exit $$status

# Lossless PNG compression of generated screenshots (issue #31), for any screenshots folder:
# oxipng (MIT) in its own image, pinned by tag and digest. Only the encoding changes (same
# pixels, size and colours; text chunks dropped, colour chunks kept); a file is rewritten only
# when the result is smaller, and the same input gives the same bytes on any machine and thread
# count, so two regenerations in a row still differ only where the screens differ.
OXIPNG_IMAGE ?= ghcr.io/shssoichiro/oxipng:v9.1.5@sha256:e1623b0da9f14b63b242ffb78e4eef4ba0f09c9159880d238665af4654c75b4f
OXIPNG_FLAGS := --opt 4 --strip safe
SCREENSHOTS_DIR ?= docs/uat/screenshots

compress-screenshots: check-engine ## Compress the PNGs under SCREENSHOTS_DIR losslessly (default docs/uat/screenshots)
	@[ -d "$(SCREENSHOTS_DIR)" ] || { echo "No such folder: $(SCREENSHOTS_DIR)" >&2; exit 1; }
	@before=$$(du -sb "$(SCREENSHOTS_DIR)" | cut -f1); \
	$(CONTAINER_ENGINE) run --rm -v "$(CURDIR)/$(SCREENSHOTS_DIR):/png:Z" $(OXIPNG_IMAGE) \
	  $(OXIPNG_FLAGS) --recursive --quiet /png; \
	after=$$(du -sb "$(SCREENSHOTS_DIR)" | cut -f1); \
	echo "Compressed $(SCREENSHOTS_DIR): $$before -> $$after bytes."

# --- Formatting ----------------------------------------------------------------------------

fmt: ## Auto-format and auto-fix (ruff, prettier, eslint)
	cd core && $(UV_RUN) ruff check --fix . && $(UV_RUN) ruff format .
	cd backend && $(UV_RUN) ruff check --fix . && $(UV_RUN) ruff format .
	cd frontend && $(PNPM) run fmt

# --- Containers ----------------------------------------------------------------------------

stop: ## Stop one service, keep the others (SERVICE=backend|worker|frontend|db)
	@[ -n "$(SERVICE)" ] || { echo "Usage: make stop SERVICE=backend|worker|frontend|db" >&2; exit 1; }
	$(COMPOSE) stop $(SERVICE)

up: check-engine ## Build, validate the configuration (check-config), then start the stack
	$(COMPOSE) build
	@$(MAKE) --no-print-directory check-config || { \
	  echo "make up: invalid configuration (see the message above); nothing was started." >&2; exit 1; }
	$(COMPOSE) up -d
	@echo "Build $(GIT_COMMIT). Frontend: $(FRONTEND_URL)  Backend: $(BACKEND_URL)/health"

down: ## Stop the stack (keeps the database volume)
	$(COMPOSE) down

logs: ## Follow container logs
	$(COMPOSE) logs -f

ps: ## Show container status
	$(COMPOSE) ps

wait: ## Wait until the backend reports ready (database reachable)
	@echo "Waiting for the backend to become ready..."
	@for i in $$(seq 1 60); do \
	  if $(COMPOSE) exec -T backend python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=2).status == 200 else 1)" >/dev/null 2>&1; then \
	    echo "Backend ready."; exit 0; \
	  fi; \
	  sleep 2; \
	done; \
	echo "Backend not ready after 120 s. Check 'make logs'." >&2; exit 1

db-shell: ## Open psql in the database container (credentials from .env; also reads SQL from stdin)
	$(COMPOSE) exec $$([ -t 0 ] || echo -T) db sh -c 'exec psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

seed: ## Import demo package 1.0.0 (no-op if present), demo users (development), wait for runs
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli import-package /app/data/synthetic/packages/demo-1.0.0 --yes
	@if [ "$(APP_ENV)" = "development" ]; then \
	  $(COMPOSE) exec -T backend python -m solidaritynode_backend.cli seed-demo-users; \
	else echo "APP_ENV=$(APP_ENV): demo users not created."; fi
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli wait-runs --timeout 180

import-package: check-engine ## Validate, preview and import a data package (PKG=dir or archive; YES=1 skips the question)
	@[ -n "$(PKG)" ] || { echo "Usage: make import-package PKG=<directory or .zip/.tar.gz>" >&2; exit 1; }
	@[ -e "$(PKG)" ] || { echo "make import-package: $(PKG) not found" >&2; exit 1; }
	@pack() { if [ -d "$(PKG)" ]; then tar -C "$(PKG)" -cf - .; else cat "$(PKG)"; fi; }; \
	rc=0; pack | $(COMPOSE) exec -T backend python -m solidaritynode_backend.cli import-package - --preview-only || rc=$$?; \
	[ $$rc -eq 3 ] && exit 0; [ $$rc -eq 0 ] || exit $$rc; \
	if [ "$(YES)" != "1" ]; then \
	  read -r -p "Import this package? Type 'yes' to confirm: " answer || answer=""; \
	  [ "$$answer" = "yes" ] || { echo "Aborted; nothing imported."; exit 1; }; \
	fi; \
	pack | $(COMPOSE) exec -T backend python -m solidaritynode_backend.cli import-package - --yes

activate-version: check-engine ## Make an earlier imported data version active again (VERSION=x.y.z; YES=1 skips the question)
	@[ -n "$(VERSION)" ] || { echo "Usage: make activate-version VERSION=<x.y.z> [PACKAGE_ID=...]" >&2; exit 1; }
	@args="$(VERSION)$(if $(PACKAGE_ID), --package-id $(PACKAGE_ID),)"; \
	rc=0; $(COMPOSE) exec -T backend python -m solidaritynode_backend.cli activate-version $$args || rc=$$?; \
	[ $$rc -eq 3 ] && exit 0; [ $$rc -eq 0 ] || exit $$rc; \
	if [ "$(YES)" != "1" ]; then \
	  read -r -p "Make it active? Type 'yes' to confirm: " answer || answer=""; \
	  [ "$$answer" = "yes" ] || { echo "Aborted; nothing changed."; exit 1; }; \
	fi; \
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli activate-version $$args --yes

expire-samples: check-engine ## Delete expired run samples now (DAYS=<n> for this call; DRY_RUN=1 lists only)
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli expire-samples \
	  $(if $(DAYS),--days $(DAYS)) $(if $(filter 1,$(DRY_RUN)),--dry-run)

clear-login-locks: check-engine ## Clear sign-in locks: EMAIL=<address>, or all when not set
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli clear-login-locks \
	  $(if $(EMAIL),--email "$(EMAIL)",--all)

create-admin: check-engine ## Create the first administrator interactively (e-mail address and name)
	$(COMPOSE) exec backend python -m solidaritynode_backend.cli create-admin

login-link: check-engine ## Print a one-time sign-in link for an active user (EMAIL=…); sends no e-mail
	@[ -n "$(EMAIL)" ] || { echo "Usage: make login-link EMAIL=<address>" >&2; exit 1; }
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli login-link "$(EMAIL)"

schemas: ## Export the scenario JSON Schema, OpenAPI and message templates; regenerate frontend API types
	cd backend && $(UV_RUN) python -m solidaritynode_backend.cli export-schemas ../docs/schemas
	cp docs/schemas/messages.json frontend/src/api/messages.json
	cd frontend && $(PNPM) run gen:api

reset: check-engine ## DELETE the database and results volumes, restart, migrate and seed (asks unless FORCE=1)
	@if [ "$(FORCE)" != "1" ]; then \
	  echo "This stops the stack and DELETES the database and results volumes (all local data)."; \
	  read -r -p "Type 'yes' to continue: " answer || answer=""; \
	  [ "$$answer" = "yes" ] || { echo "Aborted."; exit 1; }; \
	fi
	$(COMPOSE) down --volumes
	$(MAKE) --no-print-directory up
	$(MAKE) --no-print-directory wait
	$(COMPOSE) exec -T backend alembic upgrade head
	$(MAKE) --no-print-directory seed

uat: ## Fresh state for manual testing: reset, up, then print the URLs to open
	$(MAKE) --no-print-directory reset
	$(MAKE) --no-print-directory up
	$(MAKE) --no-print-directory wait
	@echo ""
	@echo "UAT environment ready (build $(GIT_COMMIT)). Demo package 1.0.0 imported, baseline run done."
	@echo "Open:"
	@echo "  Application:    $(FRONTEND_URL)"
	@echo "  Health page:    $(FRONTEND_URL)/health"
	@echo "  Backend docs:   $(BACKEND_URL)/docs"
	@echo "  Version:        $(BACKEND_URL)/version"
	@echo "  E-mails (Mailpit): $(MAILPIT_URL)"
	@echo "Demo accounts (development only; sign in with the address, then the link or code in Mailpit):"
	@echo "  demo-admin@example.invalid    (admin: users and data packages)"
	@echo "  demo-analyst@example.invalid  (analyst: scenarios and runs)"
	@echo "Checklist: docs/uat/01-platform.md. Database: make db-shell. Logs: make logs."

# --- Hub (DEPLOYMENT_MODE=hub; ADR 0012) ----------------------------------------------------
# A hub runs as its own compose project with its own database and volumes (one database serves
# one role), next to a municipal installation started with `make up`.
HUB_PROJECT ?= solidaritynode-hub
HUB_FRONTEND_PORT ?= 8180
HUB_BACKEND_PORT ?= 8100
HUB_DB_PORT ?= 5433
HUB_COMPOSE := $(COMPOSE) -p $(HUB_PROJECT) $(HUB_LINK_HUB_FILES)
HUB_MAIL_PORT ?= 8125
HUB_ENV := DEPLOYMENT_MODE=hub FRONTEND_HOST_PORT=$(HUB_FRONTEND_PORT) \
  BACKEND_HOST_PORT=$(HUB_BACKEND_PORT) DB_HOST_PORT=$(HUB_DB_PORT) \
  MAILPIT_HOST_PORT=$(HUB_MAIL_PORT) SOLIDARITYNODE_PUBLIC_URL=http://127.0.0.1:$(HUB_FRONTEND_PORT)
HUB_CLI := $(HUB_ENV) $(HUB_COMPOSE) exec -T backend python -m solidaritynode_backend.cli
HUB_CLI_DEV := $(HUB_ENV) $(HUB_COMPOSE) exec -T \
  -e SOLIDARITYNODE_DEV_INSTALLATION_TOKEN=$(HUB_LINK_DEV_TOKEN) backend \
  python -m solidaritynode_backend.cli
# The empty municipal installation of the hub UAT (packages from the hub are imported into it).
UAT_MUNI_PROJECT ?= solidaritynode-uat-municipality
UAT_MUNI_FRONTEND_PORT ?= 8280
UAT_MUNI_BACKEND_PORT ?= 8200
UAT_MUNI_DB_PORT ?= 5434
UAT_MUNI_COMPOSE := $(COMPOSE) -p $(UAT_MUNI_PROJECT) \
  $(HUB_LINK_MUNI_FILES)
UAT_MUNI_MAIL_PORT ?= 8225
UAT_MUNI_ENV := DEPLOYMENT_MODE=municipality FRONTEND_HOST_PORT=$(UAT_MUNI_FRONTEND_PORT) \
  BACKEND_HOST_PORT=$(UAT_MUNI_BACKEND_PORT) DB_HOST_PORT=$(UAT_MUNI_DB_PORT) \
  MAILPIT_HOST_PORT=$(UAT_MUNI_MAIL_PORT) \
  SOLIDARITYNODE_PUBLIC_URL=http://127.0.0.1:$(UAT_MUNI_FRONTEND_PORT) \
  SOLIDARITYNODE_HUB_URL=http://$(HUB_LINK_HOST):8080/api \
  SOLIDARITYNODE_HUB_TOKEN=$(HUB_LINK_DEV_TOKEN) SOLIDARITYNODE_HUB_SYNC_SECONDS=30
UAT_INSTALLATION ?= Study area A (UAT municipal installation)

local-up: ## Run the application without containers, fresh, on the demo data (needs a local PostGIS and Mailpit; EMPTIES the database uat)
	scripts/local-stack.sh up

local-down: ## Stop what local-up started
	scripts/local-stack.sh down

hub-link-network: check-engine ## Development only: create the network shared by a hub and a municipal installation
	@$(CONTAINER_ENGINE) network inspect $(HUB_LINK_NETWORK) >/dev/null 2>&1 || \
	  $(CONTAINER_ENGINE) network create $(HUB_LINK_NETWORK) >/dev/null

hub-up: check-engine hub-link-network ## Start a hub (own compose project; frontend :8180, API :8100 by default)
	$(MAKE) --no-print-directory up wait COMPOSE="$(HUB_COMPOSE)" $(HUB_ENV)

hub-down: hub-link-network ## Stop the hub (keeps its volumes)
	$(HUB_ENV) $(HUB_COMPOSE) down

hub-login-link: check-engine ## Hub: print a one-time sign-in link for an active user (EMAIL=…); sends no e-mail
	@[ -n "$(EMAIL)" ] || { echo "Usage: make hub-login-link EMAIL=<address>" >&2; exit 1; }
	$(HUB_CLI) login-link "$(EMAIL)"

uat-muni-login-link: check-engine ## Hub UAT: print a one-time sign-in link in its municipal installation (EMAIL=…)
	@[ -n "$(EMAIL)" ] || { echo "Usage: make uat-muni-login-link EMAIL=<address>" >&2; exit 1; }
	$(UAT_MUNI_ENV) $(UAT_MUNI_COMPOSE) exec -T backend python -m solidaritynode_backend.cli login-link "$(EMAIL)"

hub-seed: ## Register the synthetic hub sources (and demo users in development) in a hub stack
	$(COMPOSE) exec -T backend python -m solidaritynode_backend.cli hub-register-demo /app/data/synthetic/demo/hub/sources
	@if [ "$(APP_ENV)" = "development" ]; then \
	  $(COMPOSE) exec -T backend python -m solidaritynode_backend.cli seed-demo-users; fi

hub-register-source: check-engine ## Hub: register a raw source (FILE= NAME= LAYER= SOURCE_VERSION= LICENCE= ATTRIBUTION= NOTE=DP-NNN [COVERAGE= QUALITY=])
	@[ -n "$(FILE)" ] && [ -n "$(NAME)" ] && [ -n "$(LAYER)" ] && [ -n "$(SOURCE_VERSION)" ] && \
	  [ -n "$(LICENCE)" ] && [ -n "$(ATTRIBUTION)" ] && [ -n "$(NOTE)" ] || { \
	  echo "make hub-register-source: FILE, NAME, LAYER, SOURCE_VERSION, LICENCE, ATTRIBUTION and NOTE are required" >&2; exit 1; }
	@[ -f "$(FILE)" ] || { echo "make hub-register-source: $(FILE) not found" >&2; exit 1; }
	cat "$(FILE)" | $(HUB_CLI) hub-register-source - --file-name "$(notdir $(FILE))" \
	  --name "$(NAME)" --layer-type "$(LAYER)" --version "$(SOURCE_VERSION)" --licence "$(LICENCE)" \
	  --attribution "$(ATTRIBUTION)" --processing-note "$(NOTE)" \
	  --coverage "$(or $(COVERAGE),national)" --quality "$(or $(QUALITY),open_data)"

hub-export-package: check-engine ## Hub: write a published package archive (STUDY_AREA= VERSION= [OUT=dir])
	@[ -n "$(STUDY_AREA)" ] && [ -n "$(VERSION)" ] || { echo "Usage: make hub-export-package STUDY_AREA=<id> VERSION=<x.y.z> [OUT=dir]" >&2; exit 1; }
	@out="$(or $(OUT),.)"; mkdir -p "$$out"; target="$$out/$(STUDY_AREA)-$(VERSION).zip"; \
	if $(HUB_CLI) hub-export-package "$(STUDY_AREA)" "$(VERSION)" - > "$$target"; then \
	  echo "wrote $$target (import it with: make import-package PKG=$$target)"; \
	else echo "make hub-export-package: failed; $$target is incomplete" >&2; exit 1; fi

uat-hub: check-engine hub-link-network ## Hub UAT: fresh hub (:8180) with demo sources and an empty municipal installation (:8280); development only
	@[ "$(APP_ENV)" = "development" ] || { echo "make uat-hub: development only (APP_ENV=$(APP_ENV))" >&2; exit 1; }
	@if [ "$(FORCE)" != "1" ]; then \
	  echo "This DELETES the volumes of the hub UAT ($(HUB_PROJECT)) and of its municipal installation ($(UAT_MUNI_PROJECT))."; \
	  echo "Your own stack (make up) is not touched."; \
	  read -r -p "Type 'yes' to continue: " answer || answer=""; \
	  [ "$$answer" = "yes" ] || { echo "Aborted."; exit 1; }; \
	fi
	$(HUB_ENV) $(HUB_COMPOSE) down --volumes
	$(UAT_MUNI_ENV) $(UAT_MUNI_COMPOSE) down --volumes
	$(MAKE) --no-print-directory up wait hub-seed COMPOSE="$(HUB_COMPOSE)" $(HUB_ENV)
	$(HUB_CLI_DEV) hub-dev-installation "$(UAT_INSTALLATION)" study-area-a
	$(MAKE) --no-print-directory up wait COMPOSE="$(UAT_MUNI_COMPOSE)" $(UAT_MUNI_ENV)
	$(UAT_MUNI_ENV) $(UAT_MUNI_COMPOSE) exec -T backend python -m solidaritynode_backend.cli seed-demo-users
	@echo ""
	@echo "Hub UAT ready (build $(GIT_COMMIT)). Six synthetic national sources are registered; nothing is onboarded."
	@echo "The municipal installation is connected to the hub as '$(UAT_INSTALLATION)' (study-area-a, development token; syncs every 30 s)."
	@echo "Open:"
	@echo "  Hub:                     http://127.0.0.1:$(HUB_FRONTEND_PORT)"
	@echo "  Municipal installation:  http://127.0.0.1:$(UAT_MUNI_FRONTEND_PORT)  (empty: no data package yet)"
	@echo "  E-mails (Mailpit):       hub http://127.0.0.1:$(HUB_MAIL_PORT), municipal installation http://127.0.0.1:$(UAT_MUNI_MAIL_PORT)"
	@echo "Demo accounts on both (development only; sign in with the address, then the link or code in Mailpit):"
	@echo "  demo-admin@example.invalid    (admin)"
	@echo "  demo-analyst@example.invalid  (analyst)"
	@echo "Demo facility files: data/synthetic/demo/hub/imports/"
	@echo "Checklist: docs/uat/02-hub-onboarding.md. Stop: make hub-down."

images: ## Build the container images with $(CONTAINER_ENGINE)
	$(CONTAINER_ENGINE) build -f backend/Containerfile -t localhost/solidaritynode-backend:dev .
	$(CONTAINER_ENGINE) build -f frontend/Containerfile -t localhost/solidaritynode-frontend:dev frontend

# --- Documentation -------------------------------------------------------------------------

DOCS_RUN := cd tools/docs && $(UV_RUN)
DOCS_PORT ?= 8001
LYCHEE_IMAGE ?= docker.io/lycheeverse/lychee:0.24.2

docs-setup: ## Install the locked documentation tooling (MkDocs, Material, mike)
	cd tools/docs && $(UV) sync --locked

docs: docs-setup ## Serve the documentation site on http://127.0.0.1:$(DOCS_PORT) with live reload
	$(DOCS_RUN) mkdocs serve -f ../../mkdocs.yml -a 127.0.0.1:$(DOCS_PORT)

docs-build: docs-setup docs-check ## Build the documentation site into site/ with --strict
	$(DOCS_RUN) mkdocs build --strict -f ../../mkdocs.yml

docs-generate: ## Regenerate the ADR index, specs index, open-question counts and the references page
	python3 scripts/docs_indexes.py
	python3 scripts/references.py

refs: ## Regenerate docs/specs/references.md from docs/references.bib (PAPER=N: list that paper's sources; BIB=1: as BibTeX)
	python3 scripts/references.py $(if $(PAPER),--paper $(PAPER)) $(if $(BIB),--bib)

refs-doi: ## Check every DOI in docs/references.bib at Crossref (needs the network)
	python3 scripts/references.py --check-doi

docs-check: ## Check the generated docs blocks, the version, the Greek pages and docs/specs/source, the references page
	python3 scripts/version.py check
	python3 scripts/docs_indexes.py --check
	python3 scripts/docs_i18n.py --check
	python3 scripts/check_specs_source.py
	python3 scripts/references.py --check

docs-stamp: ## Record that a Greek page matches its English source again (PAGE=docs/x.el.md)
	@test -n "$(PAGE)" || { echo "usage: make docs-stamp PAGE=docs/user-guide/run.el.md" >&2; exit 1; }
	python3 scripts/docs_i18n.py --stamp $(PAGE)

docs-links: check-engine ## Check links in README and docs with lychee (container; also in CI)
	$(CONTAINER_ENGINE) run --rm -v "$(CURDIR):/input:ro,Z" -w /input $(LYCHEE_IMAGE) \
	  --config lychee.toml README.md CHANGELOG.md CONTRIBUTING.md 'docs/**/*.md'

deps-report: docs-setup ## Regenerate docs/architecture/dependencies.md from the lock files (needs make setup)
	PNPM=$(PNPM) python3 scripts/deps_report.py

deps-report-check: docs-setup ## Fail if dependencies.md is out of date or a licence is not allowed
	PNPM=$(PNPM) python3 scripts/deps_report.py --check

# --- Repository automation -----------------------------------------------------------------

licenses: ## Fail on dependency licences incompatible with AGPL-3.0
	cd core && $(UV_RUN) python ../scripts/check_licenses.py python
	cd backend && $(UV_RUN) python ../scripts/check_licenses.py python
	cd tools/docs && $(UV_RUN) python ../../scripts/check_licenses.py python
	cd frontend && $(PNPM) licenses list --json --long | python3 ../scripts/check_licenses.py pnpm

version: ## Print the platform version (single source: the VERSION file)
	@python3 scripts/version.py

version-sync: ## Write VERSION into pyproject.toml, package.json and the uv locks
	python3 scripts/version.py sync
	cd core && $(UV) lock
	cd backend && $(UV) lock

labels: ## Create or update GitHub labels from .github/labels.yml (needs gh auth)
	scripts/create-labels.sh

next-issue: ## List startable issues, most released work per point first, and the critical path (TRACK=, MILESTONE=, N=; needs gh auth)
	python3 scripts/next_issue.py $(if $(TRACK),--track "$(TRACK)") $(if $(MILESTONE),--milestone "$(MILESTONE)") $(if $(N),-n $(N))

progress: ## Points done and left per open milestone, statuses, critical path, decisions waiting (MILESTONE=, SUMMARY=1; needs gh auth)
	python3 scripts/progress.py $(if $(MILESTONE),--milestone "$(MILESTONE)") $(if $(SUMMARY),--summary)

progress-page: ## Regenerate the public progress page docs/progress.md and .el.md (at every release; needs gh auth)
	python3 scripts/progress.py --page

sync-status: ## Kintsugi Status from the "blocked by" links; check labels against fields; close issues whose PR merged (DRY_RUN=1 only prints)
	python3 scripts/sync_blocked_status.py $(if $(DRY_RUN),--dry-run)
	python3 scripts/kintsugi_checks.py $(if $(DRY_RUN),--dry-run)

# --- Cleaning ------------------------------------------------------------------------------

clean: ## Remove caches and build output
	rm -rf site core/.pytest_cache core/.mypy_cache core/.ruff_cache \
	       backend/.pytest_cache backend/.mypy_cache backend/.ruff_cache \
	       frontend/dist frontend/coverage frontend/node_modules/.tmp
	find core backend -type d -name __pycache__ -prune -exec rm -rf {} +

distclean: clean ## Also remove virtual environments and node_modules
	rm -rf core/.venv backend/.venv tools/docs/.venv frontend/node_modules

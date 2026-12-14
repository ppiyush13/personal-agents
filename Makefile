.PHONY: setup world demo demo-mock improve score app eval doctor lessons test clean

PY := uv run

setup:            ## install deps, browsers, env file
	bash scripts/setup.sh

world:            ## run the simulated Bayline world on :8787
	$(PY) python -m uvicorn mockworld.app:app --host 127.0.0.1 --port 8787 --reload

demo:             ## official DogBox cancellation: hosted world, smol Cloud, Notte, /__grade
	set -a; . ./.env; set +a; $(PY) python scripts/bayline_demo.py

improve:          ## gated loop: run public tasks, propose one change, re-run, promote if better
	set -a; . ./.env; set +a; $(PY) python scripts/bayline_improve.py; status=$$?; \
	$(PY) python scripts/bayline_improve_summary.py; exit $$status

score:            ## LABEL=public [TASKS=a,b] score the promoted strategy with the general agent
	set -a; . ./.env; set +a; BAYLINE_WORKER=agent $(PY) python scripts/bayline_score.py

demo-mock:        ## the three simulated chores against the local mock world
	$(PY) pa demo

eval:             ## baseline vs improved scores
	$(PY) pa eval --compare

app:              ## build the Tabby product app (served at :13130/app)
	cd dashboard/app && npm install --no-audit --no-fund && npm run build

dashboard:        ## read-only status page on :13130
	python3 dashboard/server.py

doctor:           ## check keys, CLIs and config
	$(PY) pa doctor

lessons:          ## what the agent learned from its traces
	$(PY) pa lessons

test:
	$(PY) pytest -q

clean:
	rm -rf artifacts/eval-*.json artifacts/lessons.json .pytest_cache

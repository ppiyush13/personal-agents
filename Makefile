.PHONY: setup world demo eval doctor lessons test clean

PY := uv run

setup:            ## install deps, browsers, env file
	bash scripts/setup.sh

world:            ## run the simulated Bayline world on :8787
	$(PY) python -m uvicorn mockworld.app:app --host 127.0.0.1 --port 8787 --reload

demo:             ## run all three chores end to end
	$(PY) pa demo

eval:             ## baseline vs improved scores
	$(PY) pa eval --compare

dashboard:        ## live command center on :8099
	python3 dashboard/server.py

doctor:           ## check keys, CLIs and config
	$(PY) pa doctor

lessons:          ## what the agent learned from its traces
	$(PY) pa lessons

test:
	$(PY) pytest -q

clean:
	rm -rf artifacts/eval-*.json artifacts/lessons.json .pytest_cache

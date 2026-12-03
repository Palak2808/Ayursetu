.PHONY: install db run test eval vectors
install:   ## core dependencies
	pip install -r requirements-dev.txt
db:        ## create + seed the database
	python -m ingest.build_index --no-vectors
vectors:   ## build the ChromaDB index (needs requirements-vector.txt)
	python -m ingest.build_index
run:
	uvicorn app.main:app --reload --port 8000
test:
	pytest -q
eval:
	python -m eval.run_eval

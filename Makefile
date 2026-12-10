.PHONY: install samples web app api test eval docker

install:
	pip install -e ".[app,api,dev]"

samples:
	python scripts/generate_samples.py --out samples --count 12

web:
	uvicorn invoiceiq.api:app --reload --app-dir src

app:
	streamlit run app.py

api:
	uvicorn invoiceiq.api:app --reload

test:
	pytest -q

eval:
	python -m invoiceiq.evaluate samples --extractor rules

docker:
	docker build -t invoiceiq . && docker run --rm -p 8000:8000 --env-file .env invoiceiq

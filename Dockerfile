FROM python:3.12-slim

# Tesseract is the OCR engine; libgl/libglib are needed by OpenCV.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY app.py streamlit_ui.py ./
COPY static ./static
COPY samples ./samples
COPY .streamlit ./.streamlit

RUN useradd --create-home appuser
USER appuser

EXPOSE 8501 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Web interface + REST API on :8000. For the Streamlit dashboard instead:
#   docker run -p 8501:8501 invoiceiq streamlit run app.py --server.address=0.0.0.0
CMD ["uvicorn", "invoiceiq.api:app", "--host", "0.0.0.0", "--port", "8000"]

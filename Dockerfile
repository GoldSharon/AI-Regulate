FROM python:3.13.9-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY public_demo/requirements.txt /tmp/pdf-requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/pdf-requirements.txt
COPY assurance/requirements.lock /tmp/judges.lock
ARG INSTALL_ASSURANCE=0
RUN if [ "$INSTALL_ASSURANCE" = 1 ]; then python -m venv /opt/judges && /opt/judges/bin/pip install --no-cache-dir -r /tmp/judges.lock; fi
COPY lab ./lab
COPY public_demo/*.py public_demo/catalog.json public_demo/*.tsv ./public_demo/
COPY assurance/*.py ./assurance/
COPY evidence/manifest.json evidence/index.json evidence/SHA256SUMS ./evidence/
COPY evidence/sources ./evidence/sources
USER 65534:65534
CMD ["python", "-m", "lab.worker"]

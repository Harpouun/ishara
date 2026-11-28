# Build from the repo root so the contract is available to mock mode:
#   docker build -f backend/Dockerfile -t ishara-api .
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CONTRACTS_DIR=/srv/contracts

WORKDIR /srv/backend

COPY backend/requirements.lock ./
RUN pip install --no-deps -r requirements.lock

COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-deps .

COPY contracts/examples.json /srv/contracts/examples.json

RUN useradd --system --uid 10001 --no-create-home ishara
USER ishara

EXPOSE 8000
# Client IPs for rate limiting come from TRUSTED_PROXY_HOPS, so uvicorn's proxy headers stay off.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

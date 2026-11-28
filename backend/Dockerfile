# Build from the repo root so the contract is available to mock mode:
#   docker build -f backend/Dockerfile -t ishara-api .
#
# requirements.lock pins the runtime dependencies for this image's platform. Regenerate it after
# changing pyproject.toml dependencies (from backend/, any OS):
#   python -c "import tomllib;print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > deps.txt
#   pip install --dry-run --ignore-installed --only-binary=:all: --python-version 3.11 --implementation cp \
#     --abi cp311 --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --report report.json -r deps.txt
# then write report.json's "install" entries as name==version. Environment markers are evaluated on
# the machine running pip, so the Linux-only uvloop extra is not pinned; uvicorn uses asyncio's loop.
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

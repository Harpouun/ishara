# Build from the repo root so the ishara package (ai/) is available:
#   docker build -f worker/Dockerfile -t ishara-worker .
# CPU image: onnxruntime from PyPI has no CUDA provider, so DEVICE=cpu is what runs here.
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEVICE=cpu \
    MPLCONFIGDIR=/tmp/matplotlib

# MediaPipe pulls in OpenCV, which links against libGL and GLib even when nothing is drawn, and its
# tasks library links against EGL and GLES even on CPU.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libegl1 libgles2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY worker/requirements.lock ./worker/requirements.lock
RUN pip install --no-deps -r worker/requirements.lock

# Recognition code comes from the repo's ai/ package, never a copy (train/serve parity).
COPY ai/pyproject.toml ./ai/pyproject.toml
COPY ai/src ./ai/src
COPY worker/pyproject.toml worker/__init__.py worker/__main__.py worker/agent.py \
     worker/config.py worker/messages.py worker/models.py worker/pipeline.py ./worker/
RUN pip install --no-deps ./ai ./worker
# MediaPipe loads its native library only when the first landmarker is created, so a missing system
# library would otherwise surface on the first camera frame instead of failing the build.
RUN python -c "from mediapipe.tasks.python.core import mediapipe_c_bindings as m; m.load_raw_library()"

RUN useradd --system --uid 10001 --no-create-home ishara
USER ishara

# livekit-agents health check endpoint in start mode.
EXPOSE 8081
CMD ["python", "-m", "worker", "start"]

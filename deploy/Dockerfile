# NecroPatch control plane for a hosted instance. Build from the repository root:
#   docker build -f deploy/Dockerfile -t necropatch-server .
# Base images are build arguments so an offline or mirrored engine can substitute local tags.
ARG NODE_IMAGE=node:22-slim
ARG PYTHON_IMAGE=python:3.13.9-slim

FROM ${NODE_IMAGE} AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ${PYTHON_IMAGE}
ARG DOCKER_CLI_VERSION=27.5.1
# The static Docker CLI drives the host engine through the mounted socket.
RUN python -c "import io,tarfile,urllib.request as u; data=u.urlopen('https://download.docker.com/linux/static/stable/x86_64/docker-${DOCKER_CLI_VERSION}.tgz', timeout=120).read(); t=tarfile.open(fileobj=io.BytesIO(data)); m=t.getmember('docker/docker'); m.name='docker'; t.extract(m, '/usr/local/bin', filter='data')" \
 && docker --version
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt anthropic
COPY necropatch/ necropatch/
COPY workers/ workers/
COPY specimens/ specimens/
COPY replay.py LICENSE README.md ./
COPY --from=web /src/web/dist web/dist
ENV NECROPATCH_HOME=/data \
    NECROPATCH_PUBLIC=1 \
    PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=8s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=6)"
CMD ["python", "-m", "necropatch", "serve", "--host", "0.0.0.0", "--port", "8765"]

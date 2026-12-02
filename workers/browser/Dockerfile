FROM mcr.microsoft.com/playwright:v1.58.2-noble
WORKDIR /opt/necropatch
COPY package*.json ./
ARG NPM_REGISTRY=https://registry.npmjs.org
RUN --mount=type=secret,id=npm_ca if [ -f /run/secrets/npm_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/npm_ca; fi; npm ci --registry="$NPM_REGISTRY" --replace-registry-host=always --no-audit --no-fund --fetch-retries=1
ENV NODE_PATH=/opt/necropatch/node_modules

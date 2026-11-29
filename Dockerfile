FROM node:22-bookworm-slim AS dependencies
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

FROM python:3.12-slim
WORKDIR /app
COPY --from=dependencies /usr/local/bin/node /usr/local/bin/node
# npm lets the experiment gate install any official Node SDK release on demand (node@X.Y.Z).
COPY --from=dependencies /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm
COPY --from=dependencies /build/node_modules ./node_modules
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY hydra.py workbench.py upgrade.py semantic.py discovery.py cohort.py controlplane.py worker.mjs baseline.json sandbox_smoke.py ./
COPY fixtures/ fixtures/
COPY test_*.py ./
COPY web/ web/
COPY audit/sdk-experiment-matrix.json audit/sdk-experiment-matrix.json
COPY audit/upgrade-evidence/affected-to-fixed.json audit/upgrade-evidence/affected-to-fixed.json
COPY audit/historical-discovery/campaign.json audit/historical-discovery/campaign.json
RUN mkdir /var/lib/hydra
ENV HYDRA_BIND=0.0.0.0 HYDRA_DB=/var/lib/hydra/workbench.sqlite PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["python", "hydra.py", "serve"]

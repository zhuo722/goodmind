# GoodMind in one image: the Next.js frontend in front, the FastAPI backend behind it on
# localhost. Used for single-service hosting (Render's free tier, see render.yaml).
# Local multi-container development still uses docker-compose.yml.
#
#   docker build -t goodmind .
#   docker run -p 10000:10000 -e AI_PROVIDER=mock goodmind

FROM node:22-slim AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# The backend runs in the same container; rewrites are fixed at build time.
ENV BACKEND_ORIGIN=http://127.0.0.1:8000
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/workspace/backend \
    NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=10000 \
    BACKEND_PORT=8000

# Node runtime for the Next.js standalone server (same Debian base, so the binary runs as is).
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node

WORKDIR /workspace
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/app ./backend/app
COPY backend/skills ./backend/skills
COPY --from=frontend /src/.next/standalone ./frontend
COPY --from=frontend /src/.next/static ./frontend/.next/static
COPY --from=frontend /src/public ./frontend/public
COPY deploy/start.sh ./start.sh
RUN chmod +x ./start.sh

EXPOSE 10000
CMD ["./start.sh"]

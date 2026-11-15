FROM node:22-alpine AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS builder
WORKDIR /app
# Either a full origin, or host:port from the hosting platform (see next.config.ts).
ARG BACKEND_ORIGIN
ARG BACKEND_HOSTPORT
ENV BACKEND_ORIGIN=$BACKEND_ORIGIN \
    BACKEND_HOSTPORT=$BACKEND_HOSTPORT
COPY --from=dependencies /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]

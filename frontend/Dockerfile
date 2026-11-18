# Development image: Vite dev server with hot reload.
FROM node:22-alpine

RUN npm install --global pnpm@11.25.0

WORKDIR /app
RUN chown node:node /app
USER node

COPY --chown=node:node package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY --chown=node:node . .

EXPOSE 5173
CMD ["pnpm", "dev", "--host", "0.0.0.0"]

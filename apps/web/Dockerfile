FROM node:20-alpine AS runtime

WORKDIR /app

# Browser traffic stays on the same origin; server requests go to the Compose API.
ENV NEXT_PUBLIC_API_BASE_URL="" \
    API_INTERNAL_URL=http://api:8000

RUN corepack enable && corepack prepare pnpm@9.15.9 --activate

COPY package.json ./
RUN pnpm install --no-frozen-lockfile

COPY . .
RUN pnpm build

EXPOSE 3000
CMD ["pnpm", "start"]

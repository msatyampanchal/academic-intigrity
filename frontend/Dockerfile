FROM node:22-slim AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Both are compiled into the build output.
ARG BACKEND_URL=http://api:8000
ARG NEXT_PUBLIC_PLATFORM_NAME="Academic Integrity Platform"
ENV BACKEND_URL=$BACKEND_URL NEXT_PUBLIC_PLATFORM_NAME=$NEXT_PUBLIC_PLATFORM_NAME NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-slim
WORKDIR /srv
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000 NEXT_TELEMETRY_DISABLED=1
COPY --from=build /src/.next/standalone ./
COPY --from=build /src/.next/static .next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]

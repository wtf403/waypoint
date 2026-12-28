FROM node:22.23.4-bookworm-slim@sha256:5ec23b7c622b00547753bc6ffd78085dd868a68aeb41c8e0a1418f033e13d96d AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY tsconfig.json mcp-env.d.ts index.ts runtime.ts ./
COPY src ./src
COPY views ./views
ENV MCP_USE_ANONYMIZED_TELEMETRY=false
RUN npm run build:inline && npm run typecheck && npm prune --omit=dev --ignore-scripts --no-audit --no-fund

FROM node:22.23.4-bookworm-slim@sha256:5ec23b7c622b00547753bc6ffd78085dd868a68aeb41c8e0a1418f033e13d96d
LABEL org.opencontainers.image.source="https://github.com/review-required/waypoint-services"
WORKDIR /app
ENV NODE_ENV=production MCP_USE_ANONYMIZED_TELEMETRY=false
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/package.json ./
COPY --from=build /app/.mcp-use/build/manifest.json ./.mcp-use/build/manifest.json
COPY --from=build /app/src/canonical.ts /app/src/inline-policy.ts ./src/
COPY --from=build /app/src/auth/authority-socket.ts /app/src/auth/opaque-review-provider.ts ./src/auth/
COPY --from=build /app/views/dashboard/contract.ts ./views/dashboard/
COPY runtime.ts ./
USER node
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=4s --start-period=10s CMD ["node","-e","fetch('http://127.0.0.1:8080/healthz').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"]
ENTRYPOINT ["node","--experimental-strip-types","runtime.ts"]

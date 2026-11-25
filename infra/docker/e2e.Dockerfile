FROM mcr.microsoft.com/playwright:v1.65.0-noble
WORKDIR /e2e
COPY apps/web/e2e/package.json apps/web/e2e/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web/e2e/playwright.config.ts ./
COPY apps/web/e2e/tests ./tests
CMD ["npx", "playwright", "test"]

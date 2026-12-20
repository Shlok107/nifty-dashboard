FROM node:22-alpine AS ui
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
ENV TZ=Asia/Kolkata PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/app/data HOME=/app/data
WORKDIR /app
COPY backend/requirements.txt ./
# EXTRA_PIP=matplotlib adds the optional chart in the email
ARG EXTRA_PIP=""
RUN pip install --no-cache-dir -r requirements.txt $EXTRA_PIP
COPY backend/app ./app
COPY --from=ui /web/out ./app/static_ui
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

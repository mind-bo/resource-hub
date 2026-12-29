FROM python:3.13-slim

RUN useradd resourcehub && mkdir /data && chown resourcehub /data

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

USER resourcehub
WORKDIR /data

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --start-interval=1s \
    CMD ["python", "-c", "import urllib.request as web; web.urlopen('http://127.0.0.1:8000/')"]

ENTRYPOINT ["python", "/app/main.py", "--host", "0.0.0.0"]

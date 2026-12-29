FROM python:3.13-slim

RUN useradd agree && mkdir /data && chown agree /data
WORKDIR /app
COPY *.py .

USER agree
ENTRYPOINT ["python", "machine.py"]

FROM python:3.12.8-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/platform
WORKDIR /opt/platform
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY shoplib ./shoplib
COPY provider ./provider
COPY loadgen ./loadgen
COPY monitor ./monitor

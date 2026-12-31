ARG PYTHON_IMAGE=docker.m.daocloud.io/library/python:3.11-slim
FROM ${PYTHON_IMAGE}

ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ARG PIP_EXTRA_INDEX_URL=https://pypi.org/simple

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

RUN if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
      sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources; \
    fi \
    && apt-get update && apt-get install -y --no-install-recommends \
      default-mysql-client \
      tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt backend/requirements.lock /tmp/req/
RUN pip install --no-cache-dir \
      --timeout 60 \
      --retries 5 \
      -i "${PIP_INDEX_URL}" \
      --extra-index-url "${PIP_EXTRA_INDEX_URL}" \
      -r /tmp/req/requirements.txt \
    && rm -rf /tmp/req

COPY deploy/docker/backend-entrypoint.sh /usr/local/bin/infrix-backend-entrypoint
RUN chmod +x /usr/local/bin/infrix-backend-entrypoint

EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/infrix-backend-entrypoint"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

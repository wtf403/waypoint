# Source-only candidate; approved immutable base image digest required at build.
ARG PYTHON_BASE
FROM ${PYTHON_BASE}
WORKDIR /app
COPY runtime/requirements-linux-cp312.sha256.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/requirements.lock && python -m pip check
COPY app.json /app/app.json
COPY app/index.html /app/app/index.html
COPY runtime/server.py /app/runtime/server.py
COPY runtime/widget_stats.py /app/runtime/widget_stats.py
COPY runtime/progress_store.py /app/runtime/progress_store.py
USER 10001:10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 31121
ENTRYPOINT ["python","/app/runtime/server.py"]

FROM python:3.13.9-slim AS python
COPY requirements.txt /tmp/service-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/service-requirements.txt

FROM php:8.4.15-cli
COPY --from=python /usr/local/bin/python3.13 /usr/local/bin/python3.13
COPY --from=python /usr/local/lib/libpython3.13.so.1.0 /usr/local/lib/libpython3.13.so.1.0
COPY --from=python /usr/local/lib/python3.13 /usr/local/lib/python3.13
RUN ldconfig && python3.13 -c "import fastapi, uvicorn, sqlite3, ssl"

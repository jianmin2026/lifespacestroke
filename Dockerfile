FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY docs ./docs
COPY examples ./examples
COPY tests ./tests

RUN pip install --no-cache-dir -e .

# HTTP-only local synthetic demonstration. Never use this image for real patient data.
LABEL org.opencontainers.image.description="LifeSpace-Stroke local synthetic demo (HTTP only)"
ENV LIFESPACE_DEMO_MODE=1
EXPOSE 8765
# Publish the port on host loopback only, for example -p 127.0.0.1:8765:8765.
CMD ["lifespacestroke", "app", "--demo", "--host", "0.0.0.0", "--port", "8765", "--allow-non-loopback"]

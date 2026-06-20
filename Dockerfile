# Use a slim Python runtime image for smaller production deployments.
FROM python:3.11-slim

# Set Python defaults for container execution.
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory for all app commands.
WORKDIR /app

# Install system packages required by mysql client libraries and build tools.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential default-libmysqlclient-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for better Docker layer caching.
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /app/requirements.txt

# Copy project files into image.
COPY . /app

# Ensure logs directory exists for gunicorn file output.
RUN mkdir -p /app/logs

# Expose FastAPI service port.
EXPOSE 8000

# Run production app server using gunicorn + uvicorn worker class.
CMD ["gunicorn", "-c", "gunicorn.conf.py", "app.main:app"]

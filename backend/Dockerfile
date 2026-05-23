FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .

# Install dependencies needed for compiling numpy/scipy if pre-built wheels aren't used
RUN apt-get update && apt-get install -y gcc g++ \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Expose the FastAPI port
EXPOSE 8000

# The command is provided by docker-compose

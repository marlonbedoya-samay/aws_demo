FROM python:3.11-slim

WORKDIR /var/task

# Instalar dependencias del sistema
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    git \
    libsndfile1 \
    libsndfile1-dev \
    libtiff-dev \
    libjpeg-dev \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

ENV MPLCONFIGDIR=/tmp
ENV NUMBA_CACHE_DIR=/tmp

# Actualizar pip
RUN pip3 install --upgrade pip setuptools wheel cython

COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# Runtime Interface Client -- necesario porque python:3.11-slim NO es una
# imagen base de AWS Lambda (no trae el cliente que implementa el Runtime
# API de Lambda). Sin esto, Lambda no tiene como invocar el handler --
# esta es la causa de "Runtime.InvalidEntrypoint" (falla con Init Duration
# ~0ms, antes de que el codigo corra). Ver roadmap.md.
RUN pip3 install --no-cache-dir awslambdaric

COPY lambda_handler.py /var/task/
COPY src/ /var/task/src/
COPY data/ /var/task/data/

ENTRYPOINT [ "python3", "-m", "awslambdaric" ]
CMD ["lambda_handler.handler"]

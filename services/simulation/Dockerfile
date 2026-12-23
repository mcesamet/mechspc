FROM debian:trixie-slim AS fenicsx
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-dolfinx-real python3-dev python3-setuptools gcc libc6-dev && \
    rm -rf /var/lib/apt/lists/* && useradd -m solver
ENV HOME=/home/solver
USER solver
WORKDIR /home/solver
COPY --chmod=644 thermal.py test_thermal.py example.json ./
ENTRYPOINT ["python3","thermal.py"]

FROM python:3.12-slim AS physicsnemo
WORKDIR /app
COPY cpu.txt ./
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu --no-deps torch==2.8.0+cpu torchvision==0.23.0+cpu && \
    pip install --no-cache-dir -r cpu.txt && pip check
COPY --chmod=644 surrogate.py test_surrogate.py ./
ENV HOME=/tmp
USER 10001
ENTRYPOINT ["python","surrogate.py"]

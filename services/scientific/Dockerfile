FROM python:3.12-slim-bookworm
WORKDIR /opt/scientific
RUN --mount=type=secret,id=ca \
    if [ -f /run/secrets/ca ]; then cp /run/secrets/ca /tmp/apt-ca; else cp /etc/ssl/certs/ca-certificates.crt /tmp/apt-ca; fi && chmod 644 /tmp/apt-ca && \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get -o Acquire::https::CaInfo=/tmp/apt-ca update && \
    apt-get -o Acquire::https::CaInfo=/tmp/apt-ca install -y --no-install-recommends libglu1-mesa libxrender1 libxcursor1 libxinerama1 libxft2 libxi6 libsm6 libgl1 libgomp1 && \
    rm -rf /var/lib/apt/lists/* /tmp/apt-ca
COPY requirements.txt .
RUN --mount=type=secret,id=ca --mount=type=cache,target=/root/.cache/pip \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi && \
    pip install --require-hashes -r requirements.txt
COPY rf.txt .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi && pip install --no-deps --require-hashes -r rf.txt && pip check
# GHSA-rr9w-vmjp-9cg9. Neither solver uses optional Pillow ImageMath.
# Exclude its vulnerable native module until a fixed wheel is available.
RUN python -c "from pathlib import Path; from PIL import _imagingmath; Path(_imagingmath.__file__).unlink()" && \
    python -c "from importlib.util import find_spec; from PIL import Image; assert find_spec('PIL._imagingmath') is None"
COPY --chown=10001 worker.py rf_check.py .
USER 10001
ENV HOME=/tmp PYBAMM_DISABLE_TELEMETRY=true
ENTRYPOINT ["python","worker.py"]
CMD ["--out","/tmp/checks.json"]

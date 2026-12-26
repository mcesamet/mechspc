FROM rust:1.94-slim-bookworm AS engine
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY crates ./crates
COPY services/api/equations.json services/api/
RUN --mount=type=secret,id=ca --mount=type=cache,target=/usr/local/cargo/registry \
    if [ -f /run/secrets/ca ]; then export CARGO_HTTP_CAINFO=/run/secrets/ca; fi && \
    cargo build --workspace --release --locked -j 3

FROM debian:bookworm-slim AS radio
COPY --from=engine /src/target/release/mechspc-radio /usr/local/bin/
ENV BIND=0.0.0.0:9010
USER 10001
CMD ["mechspc-radio"]

FROM python:3.12-slim AS checker
WORKDIR /src
COPY lean-toolchain lakefile.toml lake-manifest.json ./
COPY verification ./verification
COPY --chmod=755 tools/install-lean.sh tools/
RUN --mount=type=secret,id=ca set -eu; \
    if [ -f /run/secrets/ca ]; then export CURL_CA_BUNDLE=/run/secrets/ca; fi; \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources; \
    apt-get -o Acquire::https::CaInfo=${CURL_CA_BUNDLE:-/etc/ssl/certs/ca-certificates.crt} update; \
    apt-get -o Acquire::https::CaInfo=${CURL_CA_BUNDLE:-/etc/ssl/certs/ca-certificates.crt} install -y --no-install-recommends curl zstd; \
    bin=$(tools/install-lean.sh /opt); PATH="$bin:$PATH" lake build audit; \
    cp .lake/build/bin/audit /audit; rm -rf /opt/lean-*-linux

FROM python:3.12-slim AS api
WORKDIR /app
COPY services/api/requirements.txt .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi && pip install --no-cache-dir --require-hashes -r requirements.txt
COPY --chown=10001 services/api/*.py services/api/glasses.json services/api/equations.json services/api/*.gz ./
COPY --from=engine /src/target/release/libmechspc_native.so /app/mechspc_native.so
COPY --chmod=755 --from=checker /audit /usr/local/bin/mechspc-audit
RUN python -c "import mechspc_native"
USER 10001
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","9000"]

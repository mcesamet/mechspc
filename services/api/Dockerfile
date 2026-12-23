FROM rust:1.94-slim-bookworm AS engine
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY crates ./crates
RUN --mount=type=secret,id=ca --mount=type=cache,target=/usr/local/cargo/registry \
    if [ -f /run/secrets/ca ]; then export CARGO_HTTP_CAINFO=/run/secrets/ca; fi && \
    cargo build --workspace --release --locked -j 3

FROM debian:bookworm-slim AS radio
COPY --from=engine /src/target/release/mechspc-radio /usr/local/bin/
ENV BIND=0.0.0.0:9010
USER 10001
CMD ["mechspc-radio"]

FROM python:3.12-slim AS api
WORKDIR /app
COPY services/api/requirements.txt .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi && pip install --no-cache-dir --require-hashes -r requirements.txt
COPY --chown=10001 services/api/*.py services/api/glasses.json ./
COPY --from=engine /src/target/release/libmechspc_native.so /app/mechspc_native.so
RUN python -c "import mechspc_native"
USER 10001
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","9000"]

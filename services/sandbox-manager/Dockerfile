# Offline wheel unpack stage (contract: scripts/pip_wheels_bundle.sh). The
# bundle is unpacked into a named stage and bind-mounted into the pip RUN below,
# so the tar never lands in a shipped layer and an unchanged bundle keeps this
# stage cached. Same shape as services/chat-api/Dockerfile: without it the
# install always went to the public index (measured 2026-11-24: a single httpx
# metadata fetch took 71s, and the layer re-ran on every build because
# PIP_NO_CACHE_DIR=1 is set).
FROM python:3.13-slim-bookworm AS offline-bundles
COPY pip-wheels-bundle.tar.gz /tmp/bundles/pip-wheels-bundle.tar.gz
RUN set -eux; \
    mkdir -p /out/pip; \
    tar -xzf /tmp/bundles/pip-wheels-bundle.tar.gz -C /out/pip 2>/dev/null || true; \
    rm -rf /tmp/bundles

# Main stage. Must be its own FROM: if the pip RUN below stays inside the
# `offline-bundles` stage, its `--mount=from=offline-bundles` self-references and
# BuildKit fails with "circular dependency detected on stage: offline-bundles".
FROM python:3.13-slim-bookworm

ARG MOGO_PIP_INDEX_URL=
WORKDIR /app
COPY requirements.txt .

# pip ships its own CA bundle (vendored certifi) and ignores the system trust
# store. Behind a TLS-terminating proxy the server certificate chains to a
# private root CA that only the proxy's own store trusts, so pip's bundle fails
# the handshake with CERTIFICATE_VERIFY_FAILED while the rest of the image
# verifies the same host fine.
#
# The fix is to hand pip a CA bundle that includes the proxy's root. It is
# mounted rather than COPYed: the mount is read-only, exists only for this RUN,
# and BuildKit still folds the file's digest into the cache key -- so an
# unchanged CA hits cache just like COPY did, and the certificate never lands
# in a shipped image layer.
#
# Same contract as the other bundles (scripts/apt_packages_bundle.sh and
# friends): the file is not tracked in git. Run `bash scripts/proxy_ca_bundle.sh
# pack` once after cloning -- the bind mount fails loudly when the source is
# missing, which is deliberate, because a build that silently fell back to
# pip's own bundle would fail later with a confusing TLS error.
ARG TARGETARCH
ARG PIP_OFFLINE_INSTALL=true
RUN --mount=type=bind,from=offline-bundles,source=/out/pip,target=/tmp/pip-wheels \
    --mount=type=bind,source=proxy-root.crt,target=/tmp/proxy-root.crt \
    set -eux; \
    pip_cert_args=""; \
    if [ -s /tmp/proxy-root.crt ]; then \
        cat /etc/ssl/certs/ca-certificates.crt /tmp/proxy-root.crt > /tmp/combined-ca.crt; \
        pip_cert_args="--cert /tmp/combined-ca.crt"; \
        echo "Using system CA bundle plus the proxy root for pip"; \
    else \
        echo "No proxy root CA in the build context; pip uses its own bundle."; \
    fi; \
    wheel_arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    pip_args=""; \
    if [ "${PIP_OFFLINE_INSTALL}" = "true" ] && [ -d "/tmp/pip-wheels/${wheel_arch}" ]; then \
        pip_args="--no-index --find-links=/tmp/pip-wheels/${wheel_arch}"; \
        echo "Installing requirements.txt offline for ${wheel_arch} ($(find /tmp/pip-wheels/${wheel_arch} -name '*.whl' | wc -l) wheels)"; \
    elif [ -n "${MOGO_PIP_INDEX_URL}" ]; then \
        pip_args="--index-url ${MOGO_PIP_INDEX_URL}"; \
        echo "No offline wheel bundle for ${wheel_arch}; using ${MOGO_PIP_INDEX_URL}."; \
    else \
        echo "No offline wheel bundle for ${wheel_arch} and no MOGO_PIP_INDEX_URL; using the public index."; \
    fi; \
    python -m pip install --no-cache-dir ${pip_args} ${pip_cert_args} -r requirements.txt; \
    rm -f /tmp/combined-ca.crt

COPY app ./app
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8300"]

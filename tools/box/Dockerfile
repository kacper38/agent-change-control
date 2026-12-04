# The box (plan step 1.0a): an image in which a session builds with permission checks off. Built only by
# tools/box/box.py, which passes every pin of pins.env as a build argument and tags the image with the git SHA.
# No ARG has a default: a missing pin fails the build.
ARG NODE_IMAGE
ARG UV_IMAGE
ARG RUST_IMAGE

FROM ${UV_IMAGE} AS uv

# --- rust: the image tools/rs/vendor.sh pins, plus clippy and rustfmt; only its toolchains folder ships (#139) ---
FROM ${RUST_IMAGE} AS rust
ARG RUST_TOOLCHAIN
SHELL ["/bin/bash", "-euo", "pipefail", "-c"]
# The two components come from static.rust-lang.org, named by the toolchain's version only (plan section 7, line 18).
RUN test "$(rustc --version | cut -d' ' -f2)" = "${RUST_TOOLCHAIN}" \
 && rustup component add clippy rustfmt \
 && bin="$(rustc --print sysroot)/bin" \
 && for tool in cargo-clippy clippy-driver cargo-fmt rustfmt; do \
      test -x "${bin}/${tool}" || { echo "no ${tool} in ${bin}" >&2; exit 1; }; done

# --- tools: everything that is downloaded, checked and unpacked; nothing of this stage but its results ships ---
FROM ${NODE_IMAGE} AS tools
ARG NODE_VERSION
ARG APT_PINS
ARG PYTHON_39
ARG PYTHON_313
ARG PYTEST_39
ARG PYTEST_313
ARG RUFF
ARG GH
ARG GH_SHA256_ARM64
ARG GH_SHA256_AMD64
ARG CLAUDE_CODE
ARG TARGETARCH
SHELL ["/bin/bash", "-euo", "pipefail", "-c"]
COPY --from=uv /uv /usr/local/bin/uv
RUN test "$(node --version)" = "v${NODE_VERSION}" \
 && apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends ${APT_PINS} \
 && rm -rf /var/lib/apt/lists/*
# Two CPython builds from python-build-standalone (relocatable), each with its own pytest; ruff once.
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_NO_CACHE=1
RUN uv python install "${PYTHON_39}" "${PYTHON_313}" \
 && uv venv --python "${PYTHON_39}" /opt/venv/py39 \
 && uv venv --python "${PYTHON_313}" /opt/venv/py313 \
 && uv pip install --python /opt/venv/py39/bin/python "pytest==${PYTEST_39}" \
 && uv pip install --python /opt/venv/py313/bin/python "pytest==${PYTEST_313}" "ruff==${RUFF}"
# gh from its release tarball, checked against the checksum pinned in pins.env (not the release's own list).
RUN case "${TARGETARCH}" in arm64) sum="${GH_SHA256_ARM64}" ;; amd64) sum="${GH_SHA256_AMD64}" ;; \
      *) echo "no gh pin for ${TARGETARCH}" >&2; exit 1 ;; esac \
 && curl -fsSL -o /tmp/gh.tgz "https://github.com/cli/cli/releases/download/v${GH}/gh_${GH}_linux_${TARGETARCH}.tar.gz" \
 && echo "${sum}  /tmp/gh.tgz" | sha256sum -c - \
 && tar -xzf /tmp/gh.tgz -C /tmp \
 && install -m 0755 "/tmp/gh_${GH}_linux_${TARGETARCH}/bin/gh" /usr/local/bin/gh
RUN npm install -g --no-fund --no-audit "@anthropic-ai/claude-code@${CLAUDE_CODE}" \
 && test "$(claude --version | cut -d' ' -f1)" = "${CLAUDE_CODE}"

# --- the box ---
FROM ${NODE_IMAGE}
ARG APT_PINS
ARG RUST_APT_PINS
SHELL ["/bin/bash", "-euo", "pipefail", "-c"]
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends ${APT_PINS} \
 && apt-get install -y -qq --no-install-recommends ${RUST_APT_PINS} \
 && rm -rf /var/lib/apt/lists/*
# The toolchain and nothing else of rustup: not its cargo home, no proxy on the PATH. tools/rs/build.sh finds the
# compiler under ${RUSTUP_HOME}/toolchains/*/bin and calls it by its full path.
COPY --from=rust /usr/local/rustup/toolchains /usr/local/rustup/toolchains
ENV RUSTUP_HOME=/usr/local/rustup
COPY --from=tools /opt/python /opt/python
COPY --from=tools /opt/venv /opt/venv
# The real gh lives off the PATH; /usr/local/bin/gh is the shim that gives it the box's token (step 2.1c).
COPY --from=tools /usr/local/bin/gh /usr/local/libexec/agent-box/gh
COPY --from=tools /usr/local/lib/node_modules/@anthropic-ai /usr/local/lib/node_modules/@anthropic-ai
# Shims, not symlinks: a venv's python found through a symlink elsewhere does not see its pyvenv.cfg.
RUN ln -s ../lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe /usr/local/bin/claude \
 && for pair in python3:py313 python3.13:py313 python3.9:py39; do \
      printf '#!/bin/sh\nexec /opt/venv/%s/bin/python "$@"\n' "${pair#*:}" > "/usr/local/bin/${pair%%:*}" \
      && chmod 0755 "/usr/local/bin/${pair%%:*}"; done \
 && ln -s /opt/venv/py313/bin/ruff /usr/local/bin/ruff \
 && install -d -m 0755 -o root -g root /etc/agent-box /etc/claude-code /usr/local/share/agent-box
COPY --chown=root:root --chmod=0755 entrypoint.sh /usr/local/sbin/box-entrypoint
COPY --chown=root:root --chmod=0755 gh-shim.sh /usr/local/bin/gh
COPY --chown=root:root --chmod=0644 firewall.py marker.py doctor.py allowlist pins.env /usr/local/share/agent-box/
COPY --chown=root:root --chmod=0644 managed-settings.json /etc/claude-code/managed-settings.json
COPY --chown=root:root --chmod=0644 gitconfig /etc/gitconfig
# The CLI must stay at its pin and send no traffic beyond the model API: no updater, no telemetry.
ENV DISABLE_AUTOUPDATER=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    PYTHONDONTWRITEBYTECODE=1
# The marker is written by the entrypoint only after the firewall is set, so it doubles as the health signal.
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=1 CMD test -s /etc/agent-box/box.json
WORKDIR /work
# The image starts as root on purpose: the entrypoint sets the firewall, writes the marker and then drops to the
# user `node` (uid 1000) with no capabilities and no-new-privs. Nothing else runs as root.
ENTRYPOINT ["/usr/local/sbin/box-entrypoint"]
CMD ["bash"]

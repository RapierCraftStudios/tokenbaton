# The image the browser and phone tests run in, tagged tokenbaton-tests. Built on the runner by  tests/on-runner --setup
# from an image already there (Ubuntu 24.04, node 22, Python 3.12); everything it adds is inside it, nothing on the host.
ARG BASE
FROM ${BASE}
USER root
SHELL ["nice", "-n19", "ionice", "-c3", "bash", "-euo", "pipefail", "-c"]
# Playwright, its Chromium (1234) and WebKit (2336), where the suites look for them, and the libraries both need
ENV HOME=/home/test PLAYWRIGHT_BROWSERS_PATH=/home/test/.cache/ms-playwright
RUN export DEBIAN_FRONTEND=noninteractive; apt-get update -q; \
    apt-get install -yq --no-install-recommends tmux strace iproute2 curl procps; \
    mkdir -p "$HOME/ux"; cd "$HOME/ux"; npm init -y >/dev/null; npm install --no-audit --no-fund playwright-core@1.62.0; \
    node node_modules/playwright-core/cli.js install --with-deps chromium webkit; \
    ln -s "$PLAYWRIGHT_BROWSERS_PATH"/chromium-*/chrome-linux64/chrome /opt/test-chrome; /opt/test-chrome --version; \
    rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*.deb "$HOME/.npm" /tmp/*; chown -R 1000:1000 "$HOME"
# the idle test traces the browser with "sudo -n strace"; both are the same user here, so no root is needed
RUN printf '#!/bin/sh\n[ "$1" = -n ] && shift\nexec "$@"\n' > /usr/local/bin/sudo; chmod 755 /usr/local/bin/sudo

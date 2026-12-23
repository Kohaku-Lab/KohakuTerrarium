FROM debian:trixie-slim
COPY packages.sh /opt/kt-system/
RUN sh /opt/kt-system/packages.sh
# Docker keeps Chromium from building its own sandbox; the container is the wall here.
RUN echo 'export CHROMIUM_FLAGS="$CHROMIUM_FLAGS --no-sandbox --test-type --no-first-run"' \
    > /etc/chromium.d/kohakuterrarium
COPY desktop.sh hand.sh tint2rc /opt/kt-system/
ENV DISPLAY=:7 LANG=C.UTF-8 LC_ALL=C.UTF-8
CMD ["sh", "/opt/kt-system/desktop.sh"]

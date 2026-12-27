FROM debian:trixie-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        libatomic1 \
        libasound2t64 \
        libpulse0 \
        pulseaudio-utils \
    && rm -rf /var/lib/apt/lists/*

COPY soloist /usr/local/bin/soloist
RUN chmod 0755 /usr/local/bin/soloist

ENTRYPOINT ["/usr/local/bin/soloist"]

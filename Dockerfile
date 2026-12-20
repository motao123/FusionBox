# FusionBox trial / read-only image (CLI only; no web UI, no docker socket required).
# Usage:
#   docker build -t fusionbox .
#   docker run --rm fusionbox doctor
#   docker run --rm fusionbox status --json
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    FUSION_BASE=/opt/fusionbox \
    LANG=C.UTF-8

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl python3 \
 && rm -rf /var/lib/apt/lists/*

COPY . /opt/fusionbox
RUN chmod 755 /opt/fusionbox/fusion.sh /opt/fusionbox/install.sh \
 && ln -s /opt/fusionbox/fusion.sh /usr/local/bin/fusionbox \
 && ln -s /opt/fusionbox/fusion.sh /usr/local/bin/fb

WORKDIR /opt/fusionbox
ENTRYPOINT ["fusionbox"]
CMD ["help"]

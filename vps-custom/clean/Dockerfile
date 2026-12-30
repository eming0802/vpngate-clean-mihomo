FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends openvpn python3 curl iproute2 procps ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/vpngate
COPY app/ /opt/vpngate/
RUN chmod +x /opt/vpngate/*.sh /opt/vpngate/mihomo
ENTRYPOINT ["/bin/bash","/opt/vpngate/entrypoint.sh"]

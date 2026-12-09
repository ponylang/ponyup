FROM debian:13

LABEL org.opencontainers.image.source="https://github.com/ponylang/ponyup"

RUN apt-get update \
  && apt-get install -y --no-install-recommends \
     ca-certificates \
     curl \
     gcc \
     git \
     libc6-dev \
     libssl-dev \
     make \
     python3 \
  && rm -rf /var/lib/apt/lists/*

RUN git config --global --add safe.directory /__w/ponyup/ponyup

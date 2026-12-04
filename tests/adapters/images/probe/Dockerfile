# A test image that probes the isolation the harness applies to every attempt.
# It is built by tests/adapters/test_docker_real.py; it is not an adapter.
FROM alpine:3.20
COPY entrypoint.sh /entrypoint.sh
RUN chmod 0555 /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]

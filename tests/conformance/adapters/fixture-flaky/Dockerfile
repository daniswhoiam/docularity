# Throwaway adapter for the conformance suite's own tests: its output differs on
# every run, although adapter.yaml declares it deterministic.
# Its build context is assembled by tests/conformance/test_conformance_docker.py,
# which adds ../_fixture/entrypoint.sh.
# alpine:3.20; OCI image index digest read with docker pull on 2026-11-30.
FROM alpine:3.20@sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc
COPY entrypoint.sh /entrypoint.sh
RUN chmod 0555 /entrypoint.sh
ENV FIXTURE_FLAW=flaky
ENTRYPOINT ["/entrypoint.sh"]

#!/bin/sh
# The entrypoint of every throwaway adapter under tests/conformance/adapters/.
# The Docker-marked conformance tests copy it into each adapter's build context.
# Usage: entrypoint.sh --config <name> <input> <output>
#
# It "converts" a DOCX by reporting the SHA-256 of its bytes as Markdown and
# answers every other case the way a conforming adapter does. FIXTURE_FLAW, set in
# each adapter's Dockerfile, names the one rule that image breaks instead:
#
#   none               conforms
#   stray-file         also writes /out/debug.log
#   lenient-config     converts with any config, declared or not
#   crash-unsupported  exits 3 without a result on a format it does not support
#   wrong-version      reports engine version 1.0.1 where adapter.yaml says 1.0.0
#   flaky              adds a random token to every output
#   writes-root        writes a cache under /var/cache before converting
set -eu

flaw=${FIXTURE_FLAW:-none}
version=1.0.0
if [ "$flaw" = wrong-version ]; then
    version=1.0.1
fi

if [ "$#" -ne 4 ] || [ "$1" != --config ]; then
    echo "usage: --config <name> <input> <output>" >&2
    exit 2
fi
config=$2
input=$3
output=$4

answer() {
    printf '{"schema_version":"1","status":"%s","engine":{"name":"Fixture Engine","version":"%s"},%s}\n' \
        "$1" "$version" "$2" > "$output"
}

if [ "$config" != default ] && [ "$flaw" != lenient-config ]; then
    answer error '"error":{"type":"unknown_config","message":"only the default config exists"}'
    exit 0
fi

case "$input" in
    *.docx) ;;
    *)
        if [ "$flaw" = crash-unsupported ]; then
            echo "fixture: cannot read $input" >&2
            exit 3
        fi
        answer unsupported '"error":{"type":"unsupported_format","message":"only docx is supported"}'
        exit 0
        ;;
esac

if [ "$flaw" = writes-root ]; then
    mkdir -p /var/cache/fixture
    echo warm > /var/cache/fixture/state
fi
content="Input SHA-256 $(sha256sum "$input" | cut -d ' ' -f 1)."
if [ "$flaw" = flaky ]; then
    content="$content Token $(cat /proc/sys/kernel/random/uuid)."
fi
answer ok "\"output\":{\"format\":\"markdown\",\"content\":\"$content\"}"
if [ "$flaw" = stray-file ]; then
    echo "converted $input" > "${output%/*}/debug.log"
fi

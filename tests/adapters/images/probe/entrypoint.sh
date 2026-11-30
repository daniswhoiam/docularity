#!/bin/sh
# Usage: entrypoint.sh --config <name> <input> <output>
#
# Each config probes one property of the container the harness runs it in and
# reports what it found as the Markdown content of an ok result.
set -u

if [ "$#" -ne 4 ] || [ "$1" != "--config" ]; then
    echo "usage: --config <name> <input> <output>" >&2
    exit 2
fi
config=$2
input=$3
output=$4

report() {
    printf '{"schema_version":"1","status":"ok","output":{"format":"markdown","content":"%s"},"engine":{"name":"probe","version":"1"}}\n' "$1" > "$output"
}

case "$config" in
    ok)
        if [ -r "$input" ]; then report "probe ok"; else report "probe cannot read input"; fi
        ;;
    sleep)
        sleep 3600
        ;;
    crash)
        echo "probe crashed on purpose" >&2
        exit 3
        ;;
    network)
        # A kernel with tunnel modules loaded puts devices such as tunl0 and ip6tnl0,
        # down and unconfigured, into every network namespace; only interfaces that
        # are up (IFF_UP, bit 0 of flags) can carry traffic.
        up=""
        for path in /sys/class/net/*; do
            name=${path##*/}
            flags=$(cat "$path/flags")
            if [ $((flags & 1)) -eq 1 ]; then up="$up${up:+ }$name"; fi
        done
        if wget -q -T 3 -O /dev/null http://1.1.1.1/ 2>/dev/null; then
            reach="reachable"
        else
            reach="unreachable"
        fi
        report "network:$reach up:$up"
        ;;
    rootfs)
        if touch /probe-file 2>/dev/null; then report "rootfs:writable"; else report "rootfs:readonly"; fi
        ;;
    tmp)
        if { echo probe > /tmp/probe-file; } 2>/dev/null && [ "$(cat /tmp/probe-file)" = probe ]; then
            report "tmp:writable"
        else
            report "tmp:readonly"
        fi
        ;;
    input)
        if touch /in/probe-file 2>/dev/null || { echo tamper >> "$input"; } 2>/dev/null; then
            report "input:writable"
        else
            report "input:readonly"
        fi
        ;;
    *)
        printf '{"schema_version":"1","status":"error","error":{"type":"unknown-config","message":"%s"},"engine":{"name":"probe","version":"1"}}\n' "$config" > "$output"
        ;;
esac

#!/usr/bin/env bash
set -euo pipefail

if [[ $(id -u) != 0 || $# != 6 ]]; then
    echo "Usage (root): install.sh ALLOWED_PEER LISTEN_ADDRESS PORT CREDENTIAL_DIRECTORY EXPECTED_HOSTNAME WHEELHOUSE" >&2
    exit 2
fi

peer=$1
listen=$2
port=$3
credentials=$4
expected_host=$5
wheelhouse=$6
source_dir=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
identity=helpdesk-ui-vpn-observations
runtime="/opt/$identity"
configuration=/etc/openvpn-web/helpdesk-observations
units=/etc/systemd/system
route_exporter=helpdesk-ui-vpn-routes-export.service

[[ $(hostname -s) == "$expected_host" ]]
/usr/bin/python3 - "$peer" "$listen" "$port" <<'PY'
import ipaddress
import sys

peer, listener = map(ipaddress.IPv4Address, sys.argv[1:3])
assert peer != listener
assert not peer.is_unspecified and not listener.is_unspecified
port = int(sys.argv[3])
assert str(port) == sys.argv[3] and 1024 <= port <= 65535
PY
[[ -x /opt/openvpn-web/.venv/bin/python ]]
[[ -d "$wheelhouse" && ! -L "$wheelhouse" ]]
[[ -z $(ss -Hln "sport = :$port") ]]
for path in "$runtime" "$configuration" "$units/$identity.service" "$units/$identity.service.d" \
            "$units/$identity-export.service" "$units/$identity-export.timer" "$units/$route_exporter"; do
    [[ ! -e "$path" && ! -L "$path" ]]
done
for name in token.sha256 tls-cert.pem tls-key.pem; do
    [[ -f "$credentials/$name" && ! -L "$credentials/$name" ]]
done
grep -Eq '^[0-9a-f]{64}$' "$credentials/token.sha256"
openssl x509 -in "$credentials/tls-cert.pem" -noout -checkip "$listen" | grep -q 'does match'
cmp <(openssl x509 -in "$credentials/tls-cert.pem" -pubkey -noout) \
    <(openssl pkey -in "$credentials/tls-key.pem" -pubout)

if ! getent group "$identity" >/dev/null; then
    groupadd --system "$identity"
fi
install -d -o root -g root -m 0755 "$runtime"
(
    umask 022
    /usr/bin/python3 -m venv "$runtime/venv"
    "$runtime/venv/bin/python" -m pip install --no-index --disable-pip-version-check --require-hashes --no-deps \
        --find-links "$wheelhouse" --requirement "$source_dir/requirements.txt"
)
install -d -o root -g "$identity" -m 0750 "$configuration"
install -m 0644 "$source_dir/ui_vpn_observations.py" "$runtime/"
install -o root -g "$identity" -m 0640 "$source_dir/profiles.json" "$configuration/"
for name in token.sha256 tls-cert.pem tls-key.pem; do
    install -o root -g root -m 0400 "$credentials/$name" "$configuration/"
done
printf 'HELPDESK_OBSERVATIONS_PEER=%s\nHELPDESK_OBSERVATIONS_LISTEN=%s\nHELPDESK_OBSERVATIONS_PORT=%s\n' \
       "$peer" "$listen" "$port" | install -o root -g root -m 0600 /dev/stdin "$configuration/listener.env"
for unit in "$identity.service" "$identity-export.service" "$identity-export.timer" "$route_exporter"; do
    install -m 0644 "$source_dir/$unit" "$units/$unit"
done
install -d -m 0755 "$units/$identity.service.d"
printf '[Service]\nIPAddressAllow=%s/32\n' "$peer" | install -m 0644 /dev/stdin "$units/$identity.service.d/10-peer.conf"
systemd-analyze verify "$units/$identity.service" "$units/$identity-export.service" "$units/$identity-export.timer" "$units/$route_exporter"
systemctl daemon-reload
systemctl start "$identity-export.service"
systemctl start "$identity.service"
for _ in {1..20}; do
    if systemctl is-active --quiet "$identity.service" && [[ -n $(ss -Hln "sport = :$port") ]]; then
        systemctl start "$identity-export.timer"
        systemctl is-active "$identity.service" "$identity-export.timer"
        exit 0
    fi
    sleep 0.25
done
systemctl stop "$identity.service"
echo "The observation listener did not bind the expected port" >&2
exit 1

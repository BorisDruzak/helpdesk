#!/usr/bin/env bash
set -euo pipefail

if [[ $(id -u) != 0 || $# -lt 1 || $# -gt 3 ]]; then
    echo "Usage (root): provision-production.sh reader CREDENTIAL_DIRECTORY | client CA_FILE [token on stdin] | profiles EXPECTED_CURRENT_SHA256 | routes EXPECTED_CODE_SHA256 EXPECTED_EXPORTER_SHA256 | discard-inactive-reader" >&2
    exit 2
fi

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
reader=helpdesk-ui-vpn-observations-production.service
exporter=helpdesk-ui-vpn-observations-export.service
timer=helpdesk-ui-vpn-observations-export.timer
route_exporter=helpdesk-ui-vpn-routes-export.service
units=/etc/systemd/system
vpn_config=/etc/openvpn-web/helpdesk-observations-production
client_config=/etc/helpdesk/ui-vpn-observations-production

check_certificate() {
    [[ -f "$1" && ! -L "$1" ]]
    openssl x509 -in "$1" -noout -checkip 192.168.100.30 | grep -q 'does match'
    openssl x509 -in "$1" -noout -checkend 604800 >/dev/null
}

install_reader() {
    local credentials=$1
    [[ $(hostname -s) == openvpn ]]
    exec 9>/run/lock/helpdesk-ui-vpn-observations-production.lock
    flock -n 9
    local runtime=/opt/helpdesk-ui-vpn-observations
    local shared_config=/etc/openvpn-web/helpdesk-observations
    [[ -x "$runtime/venv/bin/python" ]]
    cmp "$source_dir/ui_vpn_observations.py" "$runtime/ui_vpn_observations.py"
    cmp "$source_dir/profiles.json" "$shared_config/profiles.json"
    cmp "$source_dir/$exporter" "$units/$exporter"
    cmp "$source_dir/$timer" "$units/$timer"
    [[ -z $(ss -Hln 'sport = :18451') ]]
    for path in "$vpn_config" "$units/$reader" "$units/$reader.d"; do
        [[ ! -e "$path" && ! -L "$path" ]]
    done
    for name in token.sha256 tls-cert.pem tls-key.pem; do
        [[ -f "$credentials/$name" && ! -L "$credentials/$name" ]]
    done
    grep -Eq '^[0-9a-f]{64}$' "$credentials/token.sha256"
    if cmp -s "$credentials/token.sha256" "$shared_config/token.sha256"; then
        echo "Production requires a separate observation token" >&2
        return 1
    fi
    check_certificate "$credentials/tls-cert.pem"
    cmp <(openssl x509 -in "$credentials/tls-cert.pem" -pubkey -noout) \
        <(openssl pkey -in "$credentials/tls-key.pem" -pubout)

    timer_active=0
    timer_enabled=0
    if systemctl is-active --quiet "$timer"; then timer_active=1; fi
    if systemctl is-enabled --quiet "$timer"; then timer_enabled=1; fi
    rollback_reader() {
        local result=$?
        if (( result != 0 )); then
            systemctl disable --now "$reader" >/dev/null 2>&1 || true
            if (( ! timer_active )); then systemctl stop "$timer" || true; fi
            if (( ! timer_enabled )); then systemctl disable "$timer" >/dev/null 2>&1 || true; fi
            rm -f -- "$units/$reader" "$vpn_config/token.sha256" "$vpn_config/tls-cert.pem" "$vpn_config/tls-key.pem"
            rmdir -- "$vpn_config" || true
            systemctl daemon-reload || true
        fi
    }
    trap rollback_reader EXIT

    install -d -o root -g root -m 0700 "$vpn_config"
    for name in token.sha256 tls-cert.pem tls-key.pem; do
        install -o root -g root -m 0400 "$credentials/$name" "$vpn_config/$name"
    done
    install -o root -g root -m 0644 "$source_dir/$reader" "$units/$reader"
    systemd-analyze verify "$units/$reader"
    systemctl daemon-reload
    systemctl start "$exporter"
    systemctl start "$reader"
    for _ in {1..20}; do
        if systemctl is-active --quiet "$reader" && [[ -n $(ss -Hln 'sport = :18451') ]]; then
            systemctl enable --now "$timer"
            systemctl enable "$reader"
            trap - EXIT
            systemctl is-active "$reader" "$timer"
            return
        fi
        sleep 0.25
    done
    echo "Production observation listener did not become ready" >&2
    return 1
}

install_client() {
    local ca=$1 token
    [[ $(hostname -s) == endpointplatform ]]
    [[ $(systemctl show helpdesk-server.service -p User --value) == helpdesk ]]
    exec 9>/run/lock/helpdesk-ui-vpn-observations-production.lock
    flock -n 9
    [[ ! -e "$client_config" && ! -L "$client_config" ]]
    check_certificate "$ca"
    IFS= read -r token
    [[ "$token" =~ ^[A-Za-z0-9_-]{64}$ ]]
    pending=$(mktemp -d /etc/helpdesk/.ui-vpn-observations-production.XXXXXXXX)
    trap 'rm -f -- "$pending/token" "$pending/ca.pem"; rmdir -- "$pending"' EXIT
    printf '%s\n' "$token" | install -o root -g helpdesk -m 0640 /dev/stdin "$pending/token"
    unset token
    install -o root -g helpdesk -m 0640 "$ca" "$pending/ca.pem"
    chown root:helpdesk "$pending"
    chmod 0750 "$pending"
    mv -T -- "$pending" "$client_config"
    trap - EXIT
    printf '%s\n' "$client_config"
}

refresh_profiles() (
    local expected=$1
    [[ $(hostname -s) == openvpn && "$expected" =~ ^[a-f0-9]{64}$ ]]
    exec 9>/run/lock/helpdesk-ui-vpn-observations-production.lock
    flock -n 9
    local runtime=/opt/helpdesk-ui-vpn-observations
    local shared_config=/etc/openvpn-web/helpdesk-observations
    local current="$shared_config/profiles.json"
    [[ -d "$shared_config" && ! -L "$shared_config" ]]
    [[ -f "$current" && ! -L "$current" && $(stat -c %u -- "$current") == 0 ]]
    cmp "$source_dir/ui_vpn_observations.py" "$runtime/ui_vpn_observations.py"
    cmp "$source_dir/$exporter" "$units/$exporter"
    cmp "$source_dir/$timer" "$units/$timer"

    local digest
    read -r digest _ < <(sha256sum -- "$current")
    if cmp -s "$source_dir/profiles.json" "$current"; then
        printf '%s\n' "$digest"
        return
    fi
    if [[ "$digest" != "$expected" ]]; then
        echo "Installed observation profiles do not match the expected digest" >&2
        return 1
    fi

    local pending installed=0
    pending=$(mktemp -d "$shared_config/.profiles.XXXXXXXX")
    rollback_profiles() {
        local result=$?
        if (( result != 0 && installed )); then
            if ! mv -T -- "$pending/previous" "$current"; then
                printf 'Observation profile rollback file retained at %s\n' "$pending/previous" >&2
                return
            fi
            systemctl restart "$exporter" || echo "Restored profiles could not be exported" >&2
        fi
        rm -f -- "$pending/previous" "$pending/replacement"
        rmdir -- "$pending"
        return "$result"
    }
    trap rollback_profiles EXIT
    cp -p -- "$current" "$pending/previous"
    install -g "$(stat -c %g -- "$current")" -m 0640 "$source_dir/profiles.json" "$pending/replacement"
    installed=1
    mv -T -- "$pending/replacement" "$current"
    systemctl restart "$exporter"
    read -r digest _ < <(sha256sum -- "$current")
    printf '%s\n' "$digest"
)

upgrade_routes() (
    local expected_code=$1 expected_exporter=$2
    [[ $(hostname -s) == openvpn && "$expected_code" =~ ^[a-f0-9]{64}$ && "$expected_exporter" =~ ^[a-f0-9]{64}$ ]]
    exec 9>/run/lock/helpdesk-ui-vpn-observations-production.lock
    flock -n 9
    local runtime=/opt/helpdesk-ui-vpn-observations
    local current="$runtime/ui_vpn_observations.py"
    local old_unit="$units/$exporter"
    local route_unit="$units/$route_exporter"
    for path in "$current" "$old_unit"; do
        [[ -f "$path" && ! -L "$path" && $(stat -c %u -- "$path") == 0 ]]
    done
    cmp "$source_dir/$reader" "$units/$reader"
    cmp "$source_dir/$timer" "$units/$timer"
    cmp "$source_dir/profiles.json" /etc/openvpn-web/helpdesk-observations/profiles.json
    systemctl is-active --quiet "$reader"
    systemctl is-active --quiet "$timer"
    if [[ -f "$route_unit" && ! -L "$route_unit" && $(stat -c %u -- "$route_unit") == 0 ]] &&
       cmp -s "$source_dir/ui_vpn_observations.py" "$current" &&
       cmp -s "$source_dir/$exporter" "$old_unit" &&
       cmp -s "$source_dir/$route_exporter" "$route_unit"; then
        systemctl start "$route_exporter"
        return
    fi
    [[ ! -e "$route_unit" && ! -L "$route_unit" ]]
    printf '%s  %s\n%s  %s\n' "$expected_code" "$current" "$expected_exporter" "$old_unit" | sha256sum --check --status
    local backup changed=0 reader_restarted=0
    backup=$(mktemp -d "$runtime/.routes-upgrade.XXXXXXXX")
    atomic_replace() {
        local temporary
        temporary=$(mktemp "$(dirname -- "$2")/.helpdesk-routes.XXXXXXXX")
        if ! install -m 0644 "$1" "$temporary" || ! mv -T -- "$temporary" "$2"; then
            rm -f -- "$temporary"
            return 1
        fi
    }
    cleanup_upgrade() {
        local result=$?
        if (( result != 0 && changed )); then
            if ! atomic_replace "$backup/code" "$current" || ! atomic_replace "$backup/exporter" "$old_unit"; then
                printf 'Observation rollback files retained at %s\n' "$backup" >&2
                return "$result"
            fi
            rm -f -- "$route_unit"
            systemctl daemon-reload || echo "Observation unit reload failed during rollback" >&2
            if (( reader_restarted )); then
                systemctl restart "$reader" || echo "Observation reader restart failed during rollback" >&2
            fi
        fi
        rm -f -- "$backup/code" "$backup/exporter"
        rmdir -- "$backup"
        return "$result"
    }
    trap cleanup_upgrade EXIT
    cp -- "$current" "$backup/code"
    cp -- "$old_unit" "$backup/exporter"
    changed=1
    atomic_replace "$source_dir/ui_vpn_observations.py" "$current"
    atomic_replace "$source_dir/$exporter" "$old_unit"
    atomic_replace "$source_dir/$route_exporter" "$route_unit"
    systemd-analyze verify "$old_unit" "$route_unit" "$units/$reader"
    systemctl daemon-reload
    systemctl start "$route_exporter"
    reader_restarted=1
    systemctl restart "$reader"
    for attempt in {1..20}; do
        if [[ -n $(ss -H -ltn 'src 192.168.100.30:18451') ]] && systemctl is-active --quiet "$reader"; then
            systemctl is-active --quiet "$timer"
            return
        fi
        sleep 0.25
    done
    echo "Production observation listener did not bind after restart" >&2
    return 1
)

discard_inactive_reader() {
    [[ $(hostname -s) == openvpn ]]
    exec 9>/run/lock/helpdesk-ui-vpn-observations-production.lock
    flock -n 9
    if systemctl is-active --quiet "$reader" || systemctl is-enabled --quiet "$reader"; then
        echo "Stop and disable the production observation reader before discarding its installation" >&2
        return 1
    fi
    [[ -d "$vpn_config" && ! -L "$vpn_config" && ! -L "$units/$reader" ]]
    cmp "$source_dir/$reader" "$units/$reader"
    [[ $(find "$vpn_config" -mindepth 1 -maxdepth 1 | wc -l) -eq 3 ]]
    for name in token.sha256 tls-cert.pem tls-key.pem; do
        [[ -f "$vpn_config/$name" && ! -L "$vpn_config/$name" ]]
    done
    rm -- "$vpn_config/token.sha256" "$vpn_config/tls-cert.pem" "$vpn_config/tls-key.pem" "$units/$reader"
    rmdir -- "$vpn_config"
    systemctl daemon-reload
}

case "$1" in
    reader) [[ $# == 2 ]]; install_reader "$2" ;;
    client) [[ $# == 2 ]]; install_client "$2" ;;
    profiles) [[ $# == 2 ]]; refresh_profiles "$2" ;;
    routes) [[ $# == 3 ]]; upgrade_routes "$2" "$3" ;;
    discard-inactive-reader) [[ $# == 1 ]]; discard_inactive_reader ;;
    *) exit 2 ;;
esac

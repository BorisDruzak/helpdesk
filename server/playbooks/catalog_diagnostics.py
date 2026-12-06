"""Fixed diagnostics profiles for confirmed Request Studio entries."""

import json
import re
from hashlib import sha256
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from diagnostics.capability_models import CapabilityDescriptor
from playbooks.vpn_diagnostics import VPN_ENTRY_POINT_KEY, VPN_OFFERING_CODE

PLAYBOOK_KEY = "request_scenario_diagnostics"
PLAYBOOK_VERSION = "1.0.0"
ACTOR_ID = "request-scenario-diagnostics"
CAPABILITY_ID = "catalog.scenario_diagnostics"
CAPABILITY = CapabilityDescriptor(
    id=CAPABILITY_ID,
    title="Автоматическая проверка по сценарию обращения",
    provider_id="request_studio",
    provider_type="server_connector",
    execution_target="server_connector",
    required_permission="ticket.playbook.run",
    params_schema={"type": "object", "additionalProperties": False},
    evidence={"produces_evidence": True, "kind": "catalog.diagnostics", "domain": "support", "perspective": "ticket"},
    source="server_connector",
)

_PROFILES = json.loads(Path(__file__).with_name("catalog_diagnostics_profiles.json").read_text(encoding="utf-8"))
_SYSTEMS = "section_0a4ff0f2b90f"
NEW_SERVICE_ENTRIES = (
    ("monitored_acti", _SYSTEMS, "ACTI", (
        ("unreachable", "Портал не открывается", ["акти недоступен", "не работает ACTI"], ["WEB"], "acti"),
        ("document", "Не открывается карточка или документ", ["карточка ACTI", "документ ACTI"], ["WEB", "APP"], "acti"),
    )),
    ("monitored_registry_engine", _SYSTEMS, "Реестровая система", (
        ("unreachable", "Реестр не открывается", ["Registry Engine", "реестровая система недоступна"], ["WEB"], "registry"),
        ("record", "Ошибка при работе с записью", ["карточка реестра", "ошибка реестра"], ["WEB"], "registry"),
    )),
    ("monitored_vipnet", "network", "ViPNet", (
        ("connection", "Нет защищённого подключения", ["ViPNet не подключается", "защищённая сеть"], ["NET"], "vipnet"),
        ("resource", "Недоступен ресурс в защищённой сети", ["ViPNet ресурс", "ГИСОГД через ViPNet"], ["NET"], "vipnet"),
    )),
    ("monitored_pos", _SYSTEMS, "Платформа обратной связи (ПОС)", (
        ("unreachable", "Портал не открывается", ["ПОС недоступен", "платформа обратной связи"], ["WEB"], "pos"),
        ("submission", "Ошибка при работе с обращением", ["ПОС ошибка", "обращение ПОС"], ["WEB"], "pos"),
    )),
    ("monitored_vkteams", "section_710598056869", "VK Teams", (
        ("unreachable", "Приложение или сайт не открывается", ["не работает VK Teams", "ВК Тимс"], ["WEB", "APP"], "vkteams"),
        ("login", "Не удаётся войти", ["вход VK Teams", "ВК Тимс логин"], ["WEB", "AUTH"], "vkteams"),
        ("call", "Проблема со звонком, звуком или камерой", ["звонок VK Teams", "камера VK Teams"], ["NET", "MEDIA"], "vkteams"),
    )),
)
for _key, _service, _title, _entries in NEW_SERVICE_ENTRIES:
    _offering = f"{_service}.map_{sha256(_key.encode()).hexdigest()[:32]}"
    _PROFILES[_offering] = {point[0]: [point[3], point[4]] for point in _entries}
_NETWORK = frozenset({"NET", "WEB", "AUTH"})
_CONTEXTS = {
    "NET": "network_v1", "WEB": "network_v1", "AUTH": "network_v1",
    "HEALTH": "health_v1", "FILE": "health_v1",
}
CATALOG_WEBSITE_HOSTS = {
    "frgu": "frgu3.gosuslugi.ru",
    "gos": "www.gosuslugi.ru",
    "pos": "pos.gosuslugi.ru",
    "gis": "gisogd.gov74.ru",
    "mail": "e.mail.ru",
}
_BUDGET_WEBSITES = {
    "budget_planning": ("ssl.budgetplan.minfin.ru", 80),
    "budget_registration": ("reg-gp.minfin.ru", 443),
    "budget_certificate": ("sobi.cert.roskazna.ru", 443),
}
_MONITORS = {
    "directum": ("services", "role:directum"),
    "endpoint": ("services", "endpoint-platform-health"),
    "helpdesk": ("services", "helpdesk-production-health"),
    "files": ("services", "role:file_server"),
    "file_antares": ("services", "role:file_server"),
    "file_department": ("services", "centralized-file-service"),
    "cups": ("services", "dopamine-cups-web"),
    "office": ("services", "role:onlyoffice"),
    "nextcloud": ("services", "role:nextcloud"),
    "sip": ("services", "ucm6302-pbx-sip"),
    "acti": ("services", "role:acti"),
    "registry": ("services", "registry-engine-health"),
    "vipnet": ("services", "vipnet-routing"),
    "hiwatch": ("services", "hiwatch-web"),
    **{profile: ("websites", host) for profile, host in CATALOG_WEBSITE_HOSTS.items()},
    **{profile: ("websites", host) for profile, (host, _) in _BUDGET_WEBSITES.items()},
}
_WAN = {
    "local": "transit:opnsense-to-openvpn-vlan50", "name_resolution": "internal-dns-entrypoint",
}
_PUBLIC_PORTAL_PROBES = {
    "eis": ("www.zakupki.gov.ru", 443),
    "max": ("web.max.ru", 443),
    "vkteams": ("myteam.mail.ru", 443),
}
CATALOG_FIXED_SERVICE_HOSTS = {
    "endpoint": ("endpoint.sosnadmin.local", 443),
    "directum": ("directumserver.sosnadmin.local", 80),
    "office": ("office.sosnadmin.local", 443),
    "nextcloud": ("cloud.sosnadmin.local", 443),
    **_BUDGET_WEBSITES,
    **_PUBLIC_PORTAL_PROBES,
}
CATALOG_INTERNAL_SERVICE_TCP = {
    "acti": ("192.168.100.45", 443),
    "registry": ("192.168.100.12", 443),
    "cups": ("192.168.100.17", 631),
    "sip": ("192.168.0.221", 5060),
    "file_antares": ("192.168.100.4", 445),
    "file_department": ("192.168.100.40", 445),
}
CATALOG_ROUTE_PROBES = {
    "vipnet": {"target": "172.20.59.1", "port": 443, "family": "ipv4", "timeout_ms": 3000},
}
VIPNET_RESOURCE_INPUT = "target_ipv4"
VIPNET_RESOURCE_ROUTE_PARAMS = {
    "target": {"kind": "input", "name": VIPNET_RESOURCE_INPUT},
    "port": {"kind": "literal", "value": 443},
    "family": {"kind": "literal", "value": "ipv4"},
    "timeout_ms": {"kind": "literal", "value": 3000},
}
CATALOG_RECIPE_TITLES = {
    "network_control": "Внутренний контрольный адрес Helpdesk",
    "network_local": "Внутренний доступ к Helpdesk",
    "network_name_resolution": "Разрешение внутреннего имени Helpdesk",
    "network_vpn": "Доступ до Helpdesk из текущей сети",
    "network_no_internet": "Внешний контрольный сайт",
    "network_slow": "Доступ до внешнего контрольного сайта",
    "helpdesk": "Доступность Helpdesk",
    "endpoint": "Доступность Endpoint Platform",
    "gos": "Доступность Госуслуг",
    "frgu": "Доступность ФРГУ",
    "pos": "Доступность ПОС",
    "gis": "Доступность ГИСОГД",
    "mail": "Доступность веб-почты Mail",
    "max": "Доступность веб-версии MAX",
    "vkteams": "Доступность узла VK Teams",
    "office": "Доступность сервера OnlyOffice",
    "nextcloud": "Доступность сервера Nextcloud",
}
HTTPS_RECIPE_PROFILES = frozenset(CATALOG_RECIPE_TITLES) - {"network_name_resolution"}
CATALOG_RECIPE_TITLES.update({
    f"{key}_https": f"{CATALOG_RECIPE_TITLES[key]} (HTTPS)" for key in HTTPS_RECIPE_PROFILES
})
CATALOG_RECIPE_TITLES.update({
    "acti": "Доступность ACTI по TCP/443",
    "registry": "Доступность Реестровой системы по TCP/443",
    "directum": "Доступность точки входа Directum",
    "cups": "Доступность сервера печати CUPS",
    "sip": "Доступность TCP/5060 АТС Grandstream",
    "file_antares": "Доступность SMB-порта сервера Antares",
    "file_department": "Доступность SMB-порта сервера Fileserver",
    "vipnet": "Выбор маршрута ОС до контрольного адреса ViPNet",
    "vipnet_resource": "Выбор маршрута ОС до указанного ресурса ViPNet",
    "eis": "Доступность публичного портала ЕИС",
    "budget_planning": "Доступность бюджетного планирования",
    "budget_registration": "Доступность регистрации в Электронном бюджете",
    "budget_certificate": "Доступность сервиса сертификатов Электронного бюджета",
})
CATALOG_RECIPE_TITLES["printer"] = "Служба и очередь печати на рабочем месте"
CATALOG_RECIPE_TITLES.update({
    "software_browser": "Браузеры в системной инвентаризации",
    "software_crypto": "КриптоПро CSP в системной инвентаризации",
    "software_office": "Офисный пакет в системной инвентаризации",
    "software_nextcloud": "Клиент Nextcloud в системной инвентаризации",
    "software_acti": "Клиент ACTI Sync в системной инвентаризации",
})
CATALOG_SOFTWARE_CHECKS = {
    "software_browser": (
        ("chrome", "Google Chrome"),
        ("yandex_windows", "Yandex (All Users)"),
        ("yandex_rpm", "yandex-browser"),
    ),
    "software_crypto": (("cryptopro_windows", "КриптоПро CSP"), ("cryptopro_rpm", "cprocsp")),
    "software_office": (("microsoft_365", "Microsoft 365"), ("libreoffice", "LibreOffice"), ("onlyoffice", "ONLYOFFICE")),
    "software_nextcloud": (("nextcloud", "Nextcloud"),),
    "software_acti": (("acti_sync", "ACTI Sync"),),
}
PERIPHERAL_LABELS = {
    "audio": "Аудиоустройства",
    "camera": "Видеоустройства",
    "display": "Дисплеи",
    "imaging": "Устройства обработки изображений",
    "usb": "USB-устройства",
}
CATALOG_PERIPHERAL_CHECKS = {f"peripheral_{kind}": kind for kind in PERIPHERAL_LABELS}
CATALOG_RECIPE_TITLES.update({
    profile: f"{PERIPHERAL_LABELS[kind]} в системной инвентаризации"
    for profile, kind in CATALOG_PERIPHERAL_CHECKS.items()
})
_MEDIA_CHECKS = {
    "audio": ("audio",),
    "call": ("audio", "camera"),
    "camera": ("camera",),
    "cant_call": ("audio",),
    "media_permissions": ("audio", "camera"),
    "microphone": ("audio",),
    "no_ring": ("audio",),
    "presentation": ("display",),
    "projector": ("display",),
    "screen": ("display", "audio"),
    "softphone": ("audio",),
    "speaker": ("audio",),
    "usb": ("usb",),
}
_BROWSER_OFFERING = "workplace.map_37e149857377b49e3b0fa04d68f71463"
_OFFICE_OFFERING = "workplace.map_8eff232166472b34e46aa56c244725e1"
_DIRECTUM_OFFERING = "section_0a4ff0f2b90f.map_3b56d162ee5b17a7610f29e6f69ffcfe"
_OFFICE_ENTRIES = {
    "word", "excel", "presentation", "format", "license", "word_numbering", "word_review",
    "word_merge", "excel_csv", "excel_refresh", "excel_print",
}
_NEXTCLOUD_OFFERING = "workplace.map_b29cc631be0e149937d0e8e1aaf6d99a"
_SITE_PROFILES = {
    "helpdesk.sosnadmin.local": "helpdesk",
    **{host: profile for profile, host in CATALOG_WEBSITE_HOSTS.items()},
    **{host: profile for profile, (host, _) in _PUBLIC_PORTAL_PROBES.items()},
}
_BUDGET_OFFERING = f"{_SYSTEMS}.map_07b32e23b30a9aafb0c0bb2d073c34d3"
_BUDGET_SITE_PROFILES = {host: profile for profile, (host, _) in _BUDGET_WEBSITES.items()}
_SITE_REPORT_FIELDS = {
    **{(_BUDGET_OFFERING, entry): "request_details" for entry in ("login", "error")},
    **{(_BROWSER_OFFERING, entry): f"{entry}_details" for entry in ("site", "tls", "download", "form")},
    ("other.map_ddc2f7fc64d8089319e2e41525142990", "business_system"): "request_details",
    ("other.map_9e162c1c7d796c67c9d64cdfe256a394", "undetermined"): "problem_details",
    ("other.map_e5be59fac3e02af87cde815b2750e947", "not_found"): "free_description",
}


_FILE_REPORT_FIELDS = {
    ("workplace.map_5516ad9bc1704104fad4c5e01abd4244", "scan_setup"): "scan_setup_q1",
    ("workplace.map_5e96bc1ac37fd8e3e23525cbdf523717", "scan_folder"): "problem_details",
    **{(_NEXTCLOUD_OFFERING, entry): "problem_details" for entry in ("access", "save", "link")},
    ("access.map_7ea01aa08f6d58f379f0dc8af3adab53", "file_share"): "entry_file_share",
    (_OFFICE_OFFERING, "save"): "save_facts",
    (_OFFICE_OFFERING, "word_merge"): "word_merge_q2",
    (_OFFICE_OFFERING, "office_readonly"): "office_readonly_q1",
    (_OFFICE_OFFERING, "excel_refresh"): "excel_refresh_q1",
}
_FILE_PATH_PROFILES = {
    "antares": "file_antares",
    "antares.sosnadmin.local": "file_antares",
    CATALOG_INTERNAL_SERVICE_TCP["file_antares"][0]: "file_antares",
    "fileserver": "file_department",
    "fileserver.sosnadmin.local": "file_department",
    CATALOG_INTERNAL_SERVICE_TCP["file_department"][0]: "file_department",
}
_SMB_PATH = re.compile(
    r"(?<![\w\\/:])(?:\\\\([^\\/\s]+)\\(?=[^\\/\s])|smb://([^\\/\s?#]+)/(?=[^\\/\s?#]))",
    re.IGNORECASE,
)


def recipe_digest(recipe):
    payload = json.dumps(recipe.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(payload.encode("ascii")).hexdigest()


def _reported_site_profile(offering, entry, scenario, sites):
    answers = scenario.get("answers")
    field = _SITE_REPORT_FIELDS.get((offering, entry))
    entered = answers.get(field) if field and isinstance(answers, dict) else None
    if not isinstance(entered, str) or not entered.strip():
        return None
    first = entered.split(maxsplit=1)[0].rstrip(",;")
    explicit_scheme = "://" in first
    try:
        target = urlsplit(first if explicit_scheme else f"https://{first}")
        if target.scheme not in {"https", "http"} or target.username is not None:
            return None
        profile = sites.get(target.hostname)
        if profile in _BUDGET_WEBSITES:
            _, port = _BUDGET_WEBSITES[profile]
            scheme = "http" if port == 80 else "https"
            if target.port not in {None, port} or (explicit_scheme and target.scheme != scheme):
                return None
        elif target.port not in {None, 443}:
            return None
        return profile
    except ValueError:
        return None


def _reported_file_profile(scenario, field):
    answers = scenario.get("answers")
    entered = answers.get(field) if isinstance(answers, dict) else None
    if not isinstance(entered, str):
        return None
    profiles = {
        _FILE_PATH_PROFILES.get((match[1] or match[2]).casefold().removesuffix("."))
        for match in _SMB_PATH.finditer(entered)
    }
    return next(iter(profiles)) if len(profiles) == 1 else None


@dataclass(frozen=True)
class ScenarioCheckPlan:
    signals: tuple[str, ...]
    context_profiles: tuple[str, ...]
    network: bool
    recipe_profiles: tuple[str, ...]
    monitor: tuple[str, str] | None
    vipnet_resource_ipv4: str | None = None


def _reported_vipnet_ipv4(scenario):
    answers = scenario.get("answers")
    details = answers.get("request_details") if isinstance(answers, dict) else None
    if not isinstance(details, str) or len(details) > 4096:
        return None
    candidates = set(re.findall(r"(?<![\w.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![\w.])", details))
    return next(iter(candidates)) if len(candidates) == 1 else None


def scenario_check_plan(ticket, fields=None):
    if fields is None:
        fields = getattr(ticket, "custom_fields", None)
    scenario = fields.get("request_scenario") if isinstance(fields, dict) else None
    if not isinstance(scenario, dict) or not scenario.get("session_id") or not scenario.get("version_id"):
        return None
    context = scenario.get("reported_context")
    entry = context.get("key") if isinstance(context, dict) else None
    offering = getattr(ticket, "offering_code", None)
    if not isinstance(entry, str) or not isinstance(offering, str):
        return None
    configured = _PROFILES.get(offering, {}).get(entry)
    if configured is None:
        return None
    signals, source = configured
    if signals == ["CONDITIONAL"]:
        answers = scenario.get("answers")
        answers = answers if isinstance(answers, dict) else {}
        if entry == "undetermined":
            network_issue = (
                answers.get("catalog_area") in ("network", "online_service")
                and answers.get("catalog_symptom") in ("unavailable", "cannot_open", "slow_unstable", "operation_error")
            )
        else:
            network_issue = answers.get("problem_area") == "network"
        signals, source = (["NET"], "webselect") if network_issue else (["PRESENCE"], "none")
    profiles = tuple(dict.fromkeys(_CONTEXTS[s] for s in signals if s in _CONTEXTS))
    network = bool(set(signals) & _NETWORK)
    monitor = _MONITORS.get(source) if network or source in {"cups", "endpoint", "helpdesk"} else None
    recipes = []
    file_field = _FILE_REPORT_FIELDS.get((offering, entry))
    if source == "wan":
        profile = _WAN.get(entry)
        monitor = ("services", profile) if profile else None
        if entry in {"no_internet", "slow"}:
            monitor = ("wan", "central")
        if entry in {"no_internet", "slow", "local", "name_resolution", "vpn"}:
            recipes.append("network_" + entry)
        if entry in {"no_internet", "slow"} or not recipes and network:
            recipes.append("network_control")
    elif network and source == "webselect":
        website = _reported_site_profile(offering, entry, scenario, _SITE_PROFILES)
        if website == "helpdesk":
            recipes.append(website)
        else:
            recipes.extend(("network_control", website or "network_no_internet"))
        monitor = _MONITORS.get(website, ("wan", "central"))
    elif network and source == "budget":
        website = _reported_site_profile(offering, entry, scenario, _BUDGET_SITE_PROFILES)
        recipes.extend(("network_control", website or "budget"))
        monitor = _MONITORS[website] if website else ("wan", "central")
    elif network and file_field:
        profile = _reported_file_profile(scenario, file_field)
        recipes.append("network_control")
        if profile:
            recipes.append(profile)
        elif source in {"scan_share", "office_resource"}:
            recipes.append(source)
        monitor = _MONITORS.get(profile)
    elif network and source == "esed":
        recipes.extend(("network_control", "network_no_internet", source))
        monitor = ("wan", "central")
    elif network and source == "vipnet":
        recipes.extend(("network_control", source))
        if entry == "resource":
            recipes.append("vipnet_resource")
    elif network and (
        source in CATALOG_INTERNAL_SERVICE_TCP
        or source in CATALOG_FIXED_SERVICE_HOSTS
        or source in CATALOG_WEBSITE_HOSTS
    ):
        recipes.extend(("network_control", source))
        if source in _PUBLIC_PORTAL_PROBES:
            monitor = ("wan", "central")
    elif network and source not in {"none", "access", "files"}:
        recipes.append(source)
    elif network:
        recipes.append("network_control")
    if "PRINT" in signals:
        recipes.append("printer")
    if "SCAN" in signals:
        recipes.append("peripheral_imaging")
    if "MEDIA" in signals:
        recipes.extend(f"peripheral_{kind}" for kind in _MEDIA_CHECKS.get(entry, ()))
    if "SIGN" in signals:
        recipes.append("software_crypto")
    if "APP" in signals:
        if offering == _BROWSER_OFFERING or (source == "max" and entry == "notify"):
            recipes.append("software_browser")
        elif ((offering == _OFFICE_OFFERING and entry in _OFFICE_ENTRIES)
              or (offering == _DIRECTUM_OFFERING and entry in {"editor", "template"})):
            recipes.append("software_office")
        elif offering == _NEXTCLOUD_OFFERING and entry == "sync":
            recipes.append("software_nextcloud")
        elif source == "acti" and entry == "document":
            recipes.append("software_acti")
    if (offering, entry) == (VPN_OFFERING_CODE, VPN_ENTRY_POINT_KEY):
        # The existing VPN route playbook runs independently.
        monitor = None
    if signals == ["NONE"]:
        monitor = None
    vipnet_ipv4 = _reported_vipnet_ipv4(scenario) if "vipnet_resource" in recipes else None
    return ScenarioCheckPlan(tuple(signals), profiles, network, tuple(recipes), monitor, vipnet_ipv4)


def catalog_diagnostic_playbook():
    from playbooks.catalog import normalize_playbook_draft

    return normalize_playbook_draft({
        "key": PLAYBOOK_KEY,
        "version": PLAYBOOK_VERSION,
        "name": CAPABILITY.title,
        "domain": "support",
        "owner": "helpdesk",
        "blocks": [{
            "id": "scenario_diagnostics",
            "label": CAPABILITY.title,
            "tool": CAPABILITY_ID,
            "tool_manifest": CAPABILITY.to_dict(),
            "params": {},
            "timeout_sec": 16,
        }],
    })


def matches_catalog_diagnostic_steps(steps):
    if len(steps) != 1:
        return False
    expected, = catalog_diagnostic_playbook()["steps"]
    return all(getattr(steps[0], field, None) == value for field, value in expected.items())

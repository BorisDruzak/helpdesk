"""Shared navigation for bot screens, standalone messages and attachments."""

from urllib.parse import quote


MENU = ("Главное меню", "/menu")
CANCEL_CREATION = ("Отменить создание", "/cancel-create")
MENU_HINT = "Откройте главное меню, чтобы создать или найти обращение."
CREATION_HINT = "Чтобы остановиться и вернуться в меню, нажмите «Отменить создание»."
CREATION_MODES = {"catalog", "scenario"}
MENU_CALLBACK = "screen:menu"
CANCEL_CREATION_CALLBACK = "screen:cancel-create"
REQUESTER_TICKET_PATH = "/app/requester/tickets/"


def ticket_web_action(ticket) -> tuple[str, str]:
    identifier = ticket.ticket_code or ticket.ticket_id
    return "Открыть в Helpdesk", REQUESTER_TICKET_PATH + quote(identifier, safe="")


def navigation_button(*, creating: bool = False) -> list[list[dict[str, str]]]:
    label, callback = (CANCEL_CREATION[0], CANCEL_CREATION_CALLBACK) if creating else (MENU[0], MENU_CALLBACK)
    return [[{"text": label, "callbackData": callback}]]

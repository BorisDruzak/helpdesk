"""Shared navigation for bot screens, standalone messages and attachments."""

MENU = ("Главное меню", "/menu")
CANCEL_CREATION = ("Отменить создание", "/cancel-create")
MENU_HINT = "Откройте главное меню, чтобы создать или найти обращение."
CREATION_HINT = "Чтобы остановиться и вернуться в меню, нажмите «Отменить создание»."
CREATION_MODES = {"catalog", "scenario"}
MENU_CALLBACK = "screen:menu"
CANCEL_CREATION_CALLBACK = "screen:cancel-create"


def navigation_button(*, creating: bool = False) -> list[list[dict[str, str]]]:
    label, callback = (CANCEL_CREATION[0], CANCEL_CREATION_CALLBACK) if creating else (MENU[0], MENU_CALLBACK)
    return [[{"text": label, "callbackData": callback}]]

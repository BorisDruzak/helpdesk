"""Convert plain chat replies into canonical Studio answer values."""

from math import isfinite


class AnswerFormatError(ValueError):
    pass


def input_options(field: dict) -> list[tuple[str, str | bool]]:
    if field["type"] == "checkbox":
        return [("Да", True), ("Нет", False)]
    return [(item["label"], item["value"]) for item in field.get("options", [])]


def display_answer(field: dict, answer) -> str:
    if answer is None:
        return "Не знаю"
    labels = {value: label for label, value in input_options(field)}
    if isinstance(answer, list):
        return ", ".join(labels.get(value, "Недоступное значение") for value in answer)
    return labels.get(answer, str(answer))


def parse_answer(field: dict, reply: str):
    reply = reply.strip()
    kind = field["type"]
    if reply == "/unknown" or (reply.casefold() == "не знаю" and kind == "checkbox"):
        if field.get("allow_unknown"):
            return None
        raise AnswerFormatError("Для этого вопроса нужен ответ.")
    if kind == "checkbox":
        answers = {"да": True, "нет": False, "1": True, "2": False}
        if reply.lower() not in answers:
            raise AnswerFormatError("Ответьте «да» или «нет».")
        return answers[reply.lower()]
    if kind == "number":
        try:
            value = float(reply.replace(",", "."))
        except ValueError:
            raise AnswerFormatError("Введите число.") from None
        if not isfinite(value):
            raise AnswerFormatError("Введите число.")
        return value
    if kind in {"select", "radio", "multi_select"} or kind.endswith("_picker"):
        options = input_options(field)
        parts = reply.split(",") if kind == "multi_select" else [reply]
        try:
            indexes = [int(part) for part in parts]
            if not all(1 <= index <= len(options) for index in indexes):
                raise ValueError
        except ValueError:
            raise AnswerFormatError("Введите номер варианта из списка.") from None
        values = [options[index - 1][1] for index in indexes]
        return list(dict.fromkeys(values)) if kind == "multi_select" else values[0]
    return reply

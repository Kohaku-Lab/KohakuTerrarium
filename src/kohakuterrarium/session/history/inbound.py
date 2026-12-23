"""How a logged message from elsewhere is shown."""


def as_shown(event: dict) -> dict:
    """An ``inbound_message`` row as the activity row that shows it.

    A message from another creature becomes an ``activity:wire_inbound`` row and
    a firing a ``trigger_fired`` one, the types that sessions of earlier versions
    store. Every other row, and one without a notice, is returned as it is.
    """
    notice = event.get("notice")
    if event.get("type") != "inbound_message" or not isinstance(notice, dict):
        return event
    activity = str(notice.get("activity") or "")
    kind = activity if activity == "trigger_fired" else f"activity:{activity}"
    return {**event, **notice, "type": kind}

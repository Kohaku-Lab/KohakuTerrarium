"""One request of a controller without an agent around it."""


async def asked(controller, *events) -> list:
    """Have the model answer ``events``; what the controller tells meanwhile.

    The answer joins the conversation, also what stays of one that broke off.
    """
    conversation = controller.conversation
    for message in controller.messages_of(list(events)):
        conversation.append_message(message)
    try:
        told = [event async for event in controller.run_once()]
    except Exception:
        if (left := controller.stopped_answer("", [])) is not None:
            conversation.append_message(left)
        raise
    conversation.append_message(controller.answer)
    return told

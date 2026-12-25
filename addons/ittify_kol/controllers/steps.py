"""Long forms go in steps (`data-st` in brand.js). What's wrong with one knows which step it's about, so the page opens there, and not at the first one or with everything at once."""


class Wrong(str):
    step = 0


def on(step, text):
    """`text`, about something on this step. The first step is 0, and that's where an error is that doesn't say."""
    wrong = Wrong(text)
    wrong.step = step
    return wrong


def first(errors):
    """The step to open again, for `data-st-at`. Nothing when all is well."""
    return str(min(getattr(error, "step", 0) for error in errors)) if errors else None

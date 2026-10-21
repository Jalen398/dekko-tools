"""Conservative English Messenger DOM adapter; ambiguity fails closed."""


def unique_visible(locator):
    matches = [locator.nth(i) for i in range(locator.count()) if locator.nth(i).is_visible()]
    if len(matches) != 1:
        raise ValueError("Messenger controls are missing or ambiguous. Open the conversation in Edge.")
    return matches[0]


def conversation_scope(page):
    return unique_visible(page.locator('[role="main"]'))


def composer(scope):
    return unique_visible(scope.locator('[contenteditable="true"][role="textbox"]'))


def composer_region(scope):
    # The smallest ancestor with the composer and upload input avoids message-history images.
    box = composer(scope)
    region = box.locator('xpath=ancestor::*[.//input[@type="file"]][1]')
    if region.count() != 1:
        raise ValueError("Cannot identify the attachment composer region.")
    return region


def send_control(scope):
    control = unique_visible(scope.locator('[aria-label="Send"]'))
    if not control.is_enabled():
        raise ValueError("Send is unavailable.")
    return control


def attachment_input(scope):
    inputs = composer_region(scope).locator('input[type="file"][accept*="image"]')
    if inputs.count() != 1:
        raise ValueError("Image upload control is missing or ambiguous.")
    return inputs


def attachment_ready(scope):
    region = composer_region(scope)
    return (
        region.locator(
            '[aria-label*="Remove attachment"], [aria-label*="Remove photo"], [aria-label*="Remove image"]'
        ).count()
        > 0
    )


def attachment_clear(scope):
    return not attachment_ready(scope)

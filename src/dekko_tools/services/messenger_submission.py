"""Bind a reviewed payload to DOM identities, then validate/click in one JS task.

No locator auto-wait or asynchronous boundary is allowed between the final
checks and click. DOM dispatch can be ignored by the service; observation then
reports uncertainty and never retries.
"""


class SubmissionRejected(ValueError):
    """Submission stopped with proof that the send control was never clicked."""


MARKERS = '[aria-label*="Remove attachment"], [aria-label*="Remove photo"], [aria-label*="Remove image"]'

CAPTURE = r'''async ([box, button, region, input, expected]) => {
    const originalDocument = document;
    const originalHref = location.href;
    const file = expected.image && input ? input.files[0] : null;
    if (expected.image) {
        if (!file || input.files.length !== 1) throw new Error('Attachment missing or ambiguous');
        const bytes = await file.arrayBuffer();
        const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)))
            .map(x => x.toString(16).padStart(2, '0')).join('');
        if (digest !== expected.digest || input.files.length !== 1 || input.files[0] !== file)
            throw new Error('Attachment does not match review');
    }
    const markers = region.querySelectorAll(MARKERS);
    if (document !== originalDocument || location.href !== expected.href || location.href !== originalHref
        || !box.isConnected || !button.isConnected || !region.isConnected
        || box.innerText !== expected.message || markers.length !== (expected.image ? 1 : 0))
        throw new Error('Prepared conversation changed');
    return {document, href: originalHref, box, button, region, input, file,
        marker: expected.image ? markers[0] : null, message: expected.message,
        image: expected.image, consumed: false};
}'''.replace('MARKERS', repr(MARKERS))

GUARDED_SUBMIT = r'''state => {
    if (!state || state.consumed) return false;
    state.consumed = true;
    if (state.document !== document || state.href !== location.href
        || !state.box.isConnected || !state.button.isConnected || !state.region.isConnected
        || !state.region.contains(state.box) || !state.region.contains(state.button)
        || state.button.getClientRects().length === 0
        || state.box.innerText !== state.message || state.button.disabled
        || state.button.getAttribute('aria-disabled') === 'true') return false;
    const markers = state.region.querySelectorAll(MARKERS);
    if (markers.length !== (state.image ? 1 : 0)) return false;
    if (!state.image && Array.from(state.region.querySelectorAll('input[type="file"]'))
        .some(input => input.files.length > 0)) return false;
    if (state.image && (!state.input.isConnected || state.input.files.length !== 1
        || state.input.files[0] !== state.file || markers[0] !== state.marker
        || state.region.querySelectorAll('input[type="file"]').length !== 1)) return false;
    state.button.click();
    return true;
}'''.replace('MARKERS', repr(MARKERS))

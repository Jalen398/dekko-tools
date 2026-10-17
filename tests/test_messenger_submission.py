"""Execute the actual synchronous submission guard against a synthetic JS DOM."""
import pytest
from PySide6.QtQml import QJSEngine


DOM = '''
var clicks = 0;
var location = {href: 'https://www.messenger.com/t/1'};
var document = {};
var file = {name: 'reviewed.png'};
var marker = {};
var input = {isConnected: true, files: [file]};
var box = {isConnected: true, innerText: 'reviewed'};
var button = {isConnected: true, disabled: false, getAttribute: function() {return null;},
  getClientRects: function() {return [1];}, click: function() {clicks++;}};
var region = {isConnected: true, contains: function() {return true;}, querySelectorAll: function(selector) {
  return selector === 'input[type="file"]' ? [input] : [marker];
}};
var state = {document: document, href: location.href, box: box, button: button,
  input: input, file: file, region: region, marker: marker, message: 'reviewed', image: true};
'''


@pytest.mark.parametrize('mutation', [
    "location.href = 'https://www.messenger.com/t/2';",
    'document = {};',
    'box.isConnected = false;',
    'button.isConnected = false;',
    "input.files = [{name: 'replacement.png'}];",
    'input.files = [file, {}];',
    'marker = {};',
    "box.innerText = 'changed';",
    'button.disabled = true;',
    'button.getClientRects = function() {return [];};',
    'state.image = false; region.querySelectorAll = function(s) {return s === \'input[type="file"]\' ? [input] : [];};',
])
def test_atomic_guard_blocks_changed_document_or_payload(qapp, mutation):
    from dekko_tools.services.messenger_submission import GUARDED_SUBMIT

    engine = QJSEngine()
    assert not engine.evaluate(DOM).isError()
    engine.evaluate(mutation)
    result = engine.evaluate('(' + GUARDED_SUBMIT + ')(state)')
    assert result.toBool() is False
    assert engine.evaluate('clicks').toInt() == 0


def test_atomic_guard_clicks_exact_bound_button_once(qapp):
    from dekko_tools.services.messenger_submission import GUARDED_SUBMIT

    engine = QJSEngine()
    engine.evaluate(DOM)
    assert engine.evaluate('(' + GUARDED_SUBMIT + ')(state)').toBool()
    assert engine.evaluate('clicks').toInt() == 1
    assert not engine.evaluate('(' + GUARDED_SUBMIT + ')(state)').toBool()
    assert engine.evaluate('clicks').toInt() == 1

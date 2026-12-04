"""Keeping the model on the graphics card, the shorter instructions, and the unrecognised-label list."""
import json
from referral_bot.extraction import Ollama, MODEL
from referral_bot.models import FIELDS
from referral_bot.run_log import unrecognised_labels
from referral_bot.service import add_upload, process
from referral_bot.storage import Store


class Reply:
    def __init__(self, data): self.data = data
    def json(self): return self.data
    def raise_for_status(self): pass


class Session:
    """Stands in for the two local model services."""
    def __init__(self, loaded): self.loaded, self.posts = loaded, []
    def get(self, url, timeout=None):
        return Reply({'models': self.loaded.get(url.split('/api/')[0], [])})
    def post(self, url, json=None, timeout=None):
        self.posts.append((url.split('/api/')[0], json)); return Reply({})


def client(monkeypatch, loaded):
    monkeypatch.setenv('REFERRAL_OLLAMA_URL', 'http://127.0.0.1:11435')
    monkeypatch.delenv('REFERRAL_FREE_GPU', raising=False)
    item = Ollama(MODEL); item.session = Session(loaded)
    return item


def test_other_models_are_unloaded_but_never_the_apps_own(monkeypatch):
    item = client(monkeypatch, {'http://127.0.0.1:11434': [{'name': 'qwen3:1.7b'}],
                                'http://127.0.0.1:11435': [{'name': MODEL}, {'name': 'llama3.1:8b'}]})
    assert item.free_graphics_card() == ['qwen3:1.7b', 'llama3.1:8b']
    assert item.session.posts == [('http://127.0.0.1:11434', {'model': 'qwen3:1.7b', 'keep_alive': 0}),
                                  ('http://127.0.0.1:11435', {'model': 'llama3.1:8b', 'keep_alive': 0})]


def test_freeing_the_card_can_be_switched_off(monkeypatch):
    item = client(monkeypatch, {'http://127.0.0.1:11434': [{'name': 'qwen3:1.7b'}]})
    monkeypatch.setenv('REFERRAL_FREE_GPU', '0')
    assert item.free_graphics_card() == [] and not item.session.posts


def test_placement_reports_the_share_on_the_card(monkeypatch):
    item = client(monkeypatch, {'http://127.0.0.1:11435': [{'name': MODEL, 'size': 6380784128, 'size_vram': 1662169600}]})
    assert item.placement() == 0.26
    assert client(monkeypatch, {}).placement() is None


def test_short_prompt_is_one_layer_and_names_every_field(monkeypatch):
    monkeypatch.setenv('REFERRAL_PROMPT', 'long')
    long = Ollama(MODEL)
    monkeypatch.delenv('REFERRAL_PROMPT', raising=False)  # short is the default
    short = Ollama(MODEL)
    assert not long.prompt_version.endswith('-short-v1')
    assert len(short.system) < len(long.system) / 2
    assert all(field in short.system for field in FIELDS) and '{OTHER_FIELDS}' not in short.system
    assert short.prompt_version.endswith('-short-v1') and short.prompt_digest != long.prompt_digest


def test_run_record_lists_labels_the_rules_did_not_know(tmp_path):
    store = Store(tmp_path); case = store.new_case()
    add_upload(store, case, 'referral.txt', b'REFERRAL REQUEST\nPatient name: Jane Citizen\nShoe size: 9\nShe was seen today: no concerns raised by anyone present at all.\n')
    process(store, case, engine='baseline')
    run = next((tmp_path / 'run-results' / 'app-runs').iterdir())
    details = json.loads((run / 'details.json').read_text(encoding='utf-8'))
    assert details['unrecognised_labels'] == {'Shoe size': 'Shoe size: 9'}
    assert 'Shoe size   e.g. "Shoe size: 9"' in (run / 'summary.txt').read_text(encoding='utf-8')

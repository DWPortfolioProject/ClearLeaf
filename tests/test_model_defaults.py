"""The app's model and the settings it was trained and scored with."""
from referral_bot.extraction import MODEL, Ollama


def test_defaults_are_the_tuned_small_model_short_prompt_thinking_off(monkeypatch):
    for name in ('REFERRAL_MODEL', 'REFERRAL_PROMPT', 'REFERRAL_THINKING', 'REFERRAL_WHOLE_PAGE'):
        monkeypatch.delenv(name, raising=False)
    client = Ollama()
    assert MODEL == 'clearleaf-qwen3-1.7b:q8' and client.model == MODEL
    assert client.thinking is False and client.prompt_version.endswith('-short-v1')
    assert (client.chunk_chars, client.max_lines, client.seed) == (2400, 24, None)


def test_thinking_and_long_prompt_can_still_be_chosen(monkeypatch):
    monkeypatch.setenv('REFERRAL_THINKING', '1')
    monkeypatch.setenv('REFERRAL_PROMPT', 'long')
    client = Ollama()
    assert client.thinking is True and not client.prompt_version.endswith('-short-v1')
    monkeypatch.setenv('REFERRAL_MODEL', 'some-other:model')
    assert Ollama().model == 'some-other:model'

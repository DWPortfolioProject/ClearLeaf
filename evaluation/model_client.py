"""Evaluation-only model settings; leave the frozen application extractor unchanged."""
import requests
from referral_bot.extraction import Ollama


class EvaluationSession(requests.Session):
    def __init__(self, thinking):
        super().__init__()
        self.trust_env = False
        self.thinking = thinking

    def request(self, method, url, **kwargs):
        if url == 'http://127.0.0.1:11434/api/chat' and self.thinking != 'default':
            kwargs['json'] = {**kwargs['json'], 'think': self.thinking == 'on'}
        return super().request(method, url, **kwargs)


def make_client(model, thinking='default'):
    client = Ollama(model=model)
    client.session.close()
    client.session = EvaluationSession(thinking)
    return client

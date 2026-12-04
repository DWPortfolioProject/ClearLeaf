import pytest
import requests
from evaluation.model_client import make_client


@pytest.mark.parametrize('setting,expected',[('off',False),('on',True),('default',None)])
def test_thinking_option_is_explicit_and_original_payload_unchanged(monkeypatch,setting,expected):
    calls=[]
    monkeypatch.setattr(requests.Session,'request',lambda self,method,url,**kwargs:calls.append(kwargs))
    client=make_client('qwen3:1.7b',setting)
    payload={'model':'qwen3:1.7b'}
    client.session.post('http://127.0.0.1:11434/api/chat',json=payload)
    assert calls[0]['json'].get('think') is expected
    assert 'think' not in payload
    assert client.model=='qwen3:1.7b'
    assert not client.session.trust_env


def test_inventory_requests_remain_unchanged(monkeypatch):
    calls=[]
    monkeypatch.setattr(requests.Session,'request',lambda self,method,url,**kwargs:calls.append(kwargs))
    make_client('qwen3:1.7b','off').session.get('http://127.0.0.1:11434/api/tags')
    assert 'json' not in calls[0]

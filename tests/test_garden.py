"""Regression coverage for the new Windows bridge and model settings."""
import pytest
from src.config import config, LLMConfig
from src.desktop import Garden
from src.pet_agent import PetAgent


@pytest.mark.parametrize('base', ['https://api.deepseek.com/', 'https://api.deepseek.com/v1',
                                   'https://api.deepseek.com/chat/completions'])
def test_deepseek_upgrade(monkeypatch, base):
    monkeypatch.setenv("OPENAI_API_BASE", base)
    monkeypatch.setenv("LLM_MODEL_NAME", "deepseek-v4-flash")
    llm=LLMConfig()
    llm.load_from_env()
    assert llm.api_base == 'https://api.deepseek.com'
    assert llm.model_name == 'deepseek-flash'


def test_custom_endpoint_untouched(monkeypatch):
    monkeypatch.setenv("OPENAI_API_BASE", "https://example.org/proxy/v1")
    monkeypatch.setenv("LLM_MODEL_NAME", "local-model")
    llm=LLMConfig()
    llm.load_from_env()
    assert (llm.api_base,llm.model_name)==("https://example.org/proxy/v1","local-model")


def test_offline_and_profile():
    config.llm.api_key=''
    ui=Garden()
    first=ui.request('init',{})
    assert not first['ready'] and first['history']==[]
    assert ui.request('action',{'action':'feed'})['hunger']==80
    assert '贴贴' in ui.request('chat',{'text':'你好'})['reply']
    ui.request('chat',{'text':'记住我喜欢香草'})
    assert '我喜欢香草' in ui.request('init',{})['memories']
    out=ui.request('settings',dict(name='糯米',owner='小南',thinking=True,still=False,
              model='deepseek-flash',endpoint='https://api.deepseek.com',key='test-only',forget=False))
    assert out['ready'] and out['thinking'] and 'test-only' not in str(out)
    assert 'error' in ui.request('settings',dict(endpoint='https://example.org',key='',forget=False))
    ui.request('clear',{})
    saved=Garden().request('init',{})
    assert (saved['name'],saved['owner'],saved['history'])==('糯米','小南',[])
    assert '我喜欢香草' in saved['memories']


def test_wsl_is_opt_in(brain,monkeypatch):
    monkeypatch.delenv("PET_ALLOW_WSL",raising=False)
    assert 'run_wsl' not in [t.name for t in PetAgent()._build_tools(brain.state)]

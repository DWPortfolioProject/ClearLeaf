from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]

def test_ui_complete_review(tmp_path, monkeypatch):
    monkeypatch.setenv('REFERRAL_DATA_DIR',str(tmp_path/'ui-data'))
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=20).run()
    assert not app.exception
    app.radio[0].set_value('Deterministic baseline').run()
    next(b for b in app.button if b.label=='Open example referral').click().run()
    assert not app.exception
    assert any('Configured required checks satisfied' in x.value for x in app.markdown)
    assert any('Additional information to check' in x.label for x in app.expander)
    next(x for x in app.text_area if x.label=='Review note').set_value('Checked all source documents.').run()
    next(x for x in app.checkbox if 'checked the sources' in x.label).check().run()
    next(b for b in app.button if b.label=='Save reviewed').click().run()
    assert not app.exception
    assert any('Review saved' in x.value for x in app.caption)

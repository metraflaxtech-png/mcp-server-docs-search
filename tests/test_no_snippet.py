import json

import pytest

from docs_search.cli import main


@pytest.fixture
def docs(tmp_path):
    for name, text in [('strong.md', '# Rotate keys\nRotate keys safely every 90 days.'),
                       ('weak.md', '# Guide\nManage keys.')]:
        (tmp_path / name).write_text(text, encoding='utf-8')
    return tmp_path


def test_text_output_without_snippets(docs, capsys):
    assert main(['search', 'keys', '--root', str(docs), '--no-snippet']) == 0
    out = capsys.readouterr().out
    assert 'strong.md' in out
    assert 'safely every 90 days' not in out
    # hit lines only, no indented snippet lines
    assert all(not line.startswith('   ') for line in out.splitlines())


def test_json_output_without_snippet_key(docs, capsys):
    assert main(['search', 'keys', '--root', str(docs), '--format', 'json', '--no-snippet']) == 0
    value = json.loads(capsys.readouterr().out)
    assert value['hits']
    for hit in value['hits']:
        assert 'snippet' not in hit
        assert {'path', 'heading', 'start_line', 'end_line', 'score'} == hit.keys()


def test_same_hits_and_order_as_normal_search(docs, capsys):
    assert main(['search', 'keys', '--root', str(docs), '--format', 'json']) == 0
    normal = json.loads(capsys.readouterr().out)['hits']
    assert main(['search', 'keys', '--root', str(docs), '--format', 'json', '--no-snippet']) == 0
    bare = json.loads(capsys.readouterr().out)['hits']
    assert [(h['path'], h['score']) for h in bare] == [(h['path'], h['score']) for h in normal]


def test_no_snippet_with_snippet_width_is_accepted(docs, capsys):
    assert main(['search', 'keys', '--root', str(docs), '--no-snippet', '--snippet-width', '10']) == 0
    assert 'safely' not in capsys.readouterr().out

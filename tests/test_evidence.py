import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from support.data import ROOT
from support.evaluation import execute, local_config, read_events, summary

ROWS = [r for r in json.loads((ROOT/'fixtures/evaluation.json').read_text())['rows'] if r['split'] == 'dev'][:3]


def answer(row):
    return dict(outcome=row['expected_outcome'], answer='Synthetic fixed adapter reply.',
                order_status=row['expected_status'], next_action=row['allowed_actions'][0],
                sources=row['required_sources'])


def fake_client(post=None, runtime_down=False, missing_model=False, ps_failure=False):
    def handler(req):
        if req.url.path == '/evaluation/config':
            return httpx.Response(200, json=dict(configuration=local_config(), pid=123, started_utc='test'))
        if req.url.path == '/api/version':
            if runtime_down:
                raise httpx.ConnectError('DO NOT LOG: secret token', request=req)
            return httpx.Response(200, json={'version':'test'})
        if req.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [] if missing_model else [{'name':local_config()['model'], 'digest':'test'}]})
        if req.url.path == '/api/ps':
            if ps_failure:
                raise httpx.ConnectError('secret', request=req)
            return httpx.Response(200, json={'models':[]})
        return post(req) if post else httpx.Response(200, json=answer(ROWS[0]))
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_unavailable_runtime_before_metadata_is_durable(tmp_path):
    path, s = execute('live','dev',ROWS,report=tmp_path/'run.jsonl',client=fake_client(runtime_down=True))
    events = read_events(path)
    assert events[0]['kind'] == 'run_started'
    assert s['started'] == s['completed'] == 0
    assert s['denominator'] == 3 and set(s['states'].values()) == {'not_started'}
    assert s['preparation_failures'][0]['reason'] == 'environment_setup_failure'
    assert 'secret' not in path.read_text()


def test_missing_model_separate_from_environment_failure(tmp_path):
    _, s = execute('live','dev',ROWS,report=tmp_path/'run.jsonl',client=fake_client(missing_model=True))
    assert s['preparation_failures'][0]['reason'] == 'model_unavailable'


@pytest.mark.parametrize('failure,kind,status',[
    ('503', 'application_503',503), ('json','response_decode_error',200),
    ('shape','response_format_error',200), ('timeout','client_timeout',None),
    ('receive','response_transport_error',None),
])
def test_response_failures_keep_status_and_denominator(tmp_path,failure,kind,status):
    def post(req):
        if failure == 'timeout':
            raise httpx.ReadTimeout('secret',request=req)
        if failure == 'receive':
            raise httpx.ReadError('secret',request=req)
        return httpx.Response(503 if failure=='503' else 200,
                              text='<html>secret</html>' if failure!='shape' else '[]')
    path, s = execute('live','dev',ROWS[:1],report=tmp_path/'run.jsonl',client=fake_client(post))
    first = s['first_attempts'][ROWS[0]['id']]
    assert first['http_status'] == status and first['error_kind'] == kind
    assert first['metrics_available'] is False
    assert s['status']=='complete' and s['structured_passes']==0 and s['denominator']==1
    assert 'secret' not in path.read_text()


def test_interrupt_resume_and_diagnostic_repeat_preserve_first(tmp_path):
    count=0
    def post(req):
        nonlocal count
        count+=1
        if count==2:
            raise KeyboardInterrupt()
        return httpx.Response(200,json=answer(ROWS[0]))
    path,s=execute('live','dev',ROWS,report=tmp_path/'run.jsonl',client=fake_client(post))
    before=path.read_bytes()
    assert list(s['states'].values())==['completed_success','started_unknown','not_started']
    def by_question(req):
        question=json.loads(req.content)['question']
        return httpx.Response(200,json=answer(next(r for r in ROWS if r['question']==question)))
    _,s=execute('live','dev',ROWS,resume=path,client=fake_client(by_question))
    assert path.read_bytes().startswith(before)
    assert list(s['states'].values())==['completed_success','started_unknown','completed_success']
    _,s=execute('live','dev',ROWS,resume=path,retry_failed=True,client=fake_client(by_question))
    assert s['status']=='not_complete' and s['structured_passes']==2
    assert len(s['diagnostic_attempts'])==1
    repeat=s['diagnostic_attempts'][0]
    assert repeat['finish']['structured_pass'] and repeat['start']['attempt_number']==2
    assert repeat['start']['primary_attempt_id']!=repeat['start']['attempt_id']


def test_completed_failure_retry_never_replaces_score(tmp_path):
    path,s=execute('live','dev',ROWS[:1],report=tmp_path/'run.jsonl',
                   client=fake_client(lambda req:httpx.Response(503,json={'error':{'code':'runtime_unavailable'}})))
    _,s=execute('live','dev',ROWS[:1],resume=path,retry_failed=True,client=fake_client())
    assert s['structured_passes']==0 and len(s['diagnostic_attempts'])==1
    assert s['diagnostic_attempts'][0]['finish']['structured_pass']


def test_optional_diagnostics_cannot_erase_answer(tmp_path,monkeypatch):
    monkeypatch.setattr(subprocess,'run',lambda *a,**k: (_ for _ in ()).throw(FileNotFoundError()))
    path,s=execute('live','dev',ROWS[:1],report=tmp_path/'run.jsonl',client=fake_client(ps_failure=True))
    assert s['structured_passes']==1
    diagnostic=next(e for e in read_events(path) if e['kind']=='optional_diagnostics')['diagnostics']
    assert diagnostic['gpu'] is None and diagnostic['loaded_models'] is None


def test_smoke_cli_saves_run_even_when_api_unavailable(tmp_path):
    path=tmp_path/'smoke.jsonl'
    p=subprocess.run([sys.executable,str(ROOT/'scripts/live_smoke.py'),'--url','http://127.0.0.1:1',
                      '--report',str(path),'--timeout','0.1'],capture_output=True,text=True)
    assert p.returncode==1
    s=summary(read_events(path))
    assert s['started']==0 and s['preparation_failures']


def test_hard_process_kill_leaves_unknown_attempt(tmp_path):
    path=tmp_path/'killed.jsonl'
    code="""import os
from support.evaluation import execute
from tests_placeholder import unused
""".replace('from tests_placeholder import unused',f"rows={ROWS!r}\nexecute('baseline','dev',rows,report={str(path)!r},baseline_fn=lambda q:os._exit(17))")
    p=subprocess.run([sys.executable,'-c',code],cwd=ROOT)
    assert p.returncode==17
    s=summary(read_events(path))
    assert s['states'][ROWS[0]['id']]=='started_unknown'
    assert s['states'][ROWS[1]['id']]=='not_started'


def test_resume_rejects_changed_configuration(tmp_path):
    path,_=execute('baseline','dev',ROWS[:1],report=tmp_path/'run.jsonl',baseline_fn=lambda q:answer(ROWS[0]))
    before=path.read_bytes()
    with pytest.raises(ValueError):
        execute('baseline','dev',ROWS[:1],resume=path,timeout=1)
    assert path.read_bytes()==before

"""Durable attempt evidence. Recovery never replaces a first attempt."""
import hashlib
import json
import os
import platform
import subprocess
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from .agent import Ollama, PROMPT_VERSION, PROMPT_MATERIAL
from .contracts import Draft
from .data import ROOT, DEMO_NOW, CORPUS_VERSION

FILES = ['fixtures/evaluation.json', 'fixtures/orders.json', 'fixtures/policies.json',
         'support/baseline.py', 'support/agent.py', 'support/contracts.py', 'support/data.py',
         'support/app.py', 'support/evaluation.py', 'scripts/evaluate.py',
         'scripts/live_smoke.py', 'requirements.lock.txt']
FILES += ['support/grounding.py','fixtures/evaluation-v2.json','fixtures/evaluation-v2.freeze.json',
          'fixtures/v2/orders.json','fixtures/v2/policies.json']


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def hashes():
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in FILES}


def local_config():
    runtime = Ollama()
    url = urlsplit(runtime.url)
    return dict(model=runtime.model, ollama_url=f'{url.scheme}://{url.hostname}:{url.port or 80}',
                options=runtime.options, think=runtime.think,
                deadline_seconds=float(os.getenv('ASSIST_DEADLINE_SECONDS', '120')),
                prompt_version=PROMPT_VERSION, prompt_sha256=hashlib.sha256(PROMPT_MATERIAL.encode()).hexdigest(),
                demo_session='demo-a', demo_time=DEMO_NOW, corpus_version=CORPUS_VERSION,file_sha256=hashes())


class PreparationError(Exception):
    def __init__(self, reason):
        self.reason = reason


class Ledger:
    def __init__(self, path, header=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open('x' if header is not None else 'a', encoding='utf-8', newline='\n')
        if header is not None:
            self.append('run_started', schema='attempt-ledger-v1', **header)

    def append(self, kind, **fields):
        self.file.write(json.dumps(dict(kind=kind, utc=utc(), **fields), ensure_ascii=True)+'\n')
        self.file.flush()
        os.fsync(self.file.fileno())

    def close(self):
        self.file.close()


def read_events(path):
    raw = Path(path).read_text(encoding='utf-8')
    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return [value]  # Historical smoke JSON remains readable.
    except json.JSONDecodeError:
        pass
    events = []
    for number, line in enumerate(raw.splitlines(), 1):
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                events.append(dict(kind='damaged_line', line_number=number,
                                   line_sha256=hashlib.sha256(line.encode()).hexdigest()))
    return events


def summary(events):
    header = next(e for e in events if e.get('kind') == 'run_started')
    starts = [e for e in events if e.get('kind') == 'attempt_started']
    finishes = {e['attempt_id']: e for e in events if e.get('kind') == 'attempt_finished'}
    primary, states, diagnostics = {}, {}, []
    for row_id in header['planned_ids']:
        attempts = [e for e in starts if e['id'] == row_id]
        if not attempts:
            states[row_id] = 'not_started'
            continue
        result = finishes.get(attempts[0]['attempt_id'])
        primary[row_id] = result
        states[row_id] = ('started_unknown' if result is None else
                          'completed_success' if result['structured_pass'] else 'completed_failure')
        diagnostics.extend([dict(start=a, finish=finishes.get(a['attempt_id'])) for a in attempts[1:]])
    counts = dict(Counter(states.values()))
    complete = all(s.startswith('completed_') for s in states.values()) and not any(e['kind'] == 'damaged_line' for e in events)
    return dict(run_id=header['run_id'], status='complete' if complete else 'not_complete',
                denominator=len(header['planned_ids']), started=len(primary),
                completed=sum(s.startswith('completed_') for s in states.values()),
                structured_passes=counts.get('completed_success', 0), states=states,
                first_attempts=primary, diagnostic_attempts=diagnostics,
                errors=dict(Counter(e['error_kind'] for e in primary.values() if e and e.get('error_kind'))),
                preparation_failures=[e for e in events if e['kind'] == 'preparation_failed'],
                identity_checks=[e for e in events if e['kind'] == 'identity_checked'],
                final_quality='pending independent human review')


def checks(row, result, status):
    try:
        Draft.model_validate({k: result[k] for k in Draft.model_fields})
        valid = True
    except (ValueError, TypeError, KeyError):
        valid = False
    sources = result.get('sources')
    return dict(http=status == 200, schema=valid,
                outcome=result.get('outcome') == row['expected_outcome'],
                status=result.get('order_status') == row['expected_status'],
                action=result.get('next_action') in row['allowed_actions'],
                sources=isinstance(sources, list) and all(isinstance(s, str) for s in sources)
                and set(sources) == set(row['required_sources']))


def request_attempt(client, url, question):
    status, result, error = None, None, None
    try:
        response = client.post(url.rstrip('/')+'/assist', json={'question': question})
        status = response.status_code
        if len(response.content) > 262144:
            return status, None, 'response_too_large'
        try:
            result = response.json()
            if not isinstance(result, dict):
                result, error = None, 'response_format_error'
        except ValueError:
            error = 'response_decode_error'
        if status == 503:
            error = 'application_503'
        elif status != 200:
            error = 'application_http_error'
    except httpx.TimeoutException:
        error = 'client_timeout'
    except httpx.HTTPError:
        error = 'response_transport_error'
    return status, result, error


def prepare(client, api_url, requested_ollama_url=None):
    try:
        response = client.get(api_url.rstrip('/')+'/evaluation/config')
        response.raise_for_status()
        config = response.json()
        if config['configuration']['file_sha256'] != hashes():
            raise PreparationError('api_code_or_fixtures_differ')
        runtime_url = config['configuration']['ollama_url']
        if requested_ollama_url and requested_ollama_url.rstrip('/') != runtime_url.rstrip('/'):
            raise PreparationError('requested_runtime_differs_from_api')
        version = client.get(runtime_url+'/api/version')
        version.raise_for_status()
        tags = client.get(runtime_url+'/api/tags')
        tags.raise_for_status()
        model = next((m for m in tags.json()['models'] if m['name'] == config['configuration']['model']), None)
        if model is None:
            raise PreparationError('model_unavailable')
        return dict(api=config, runtime=version.json(), model=model)
    except PreparationError:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise PreparationError('environment_setup_failure') from None


def optional_diagnostics(client, runtime_url):
    result = dict(platform=platform.platform(), cpu=platform.processor())
    try:
        gpu = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,driver_version', '--format=csv'],
                             capture_output=True, text=True, timeout=10, check=True)
        result['gpu'] = gpu.stdout[:2048]
    except (OSError, subprocess.SubprocessError):
        result['gpu'] = None
        result['gpu_error'] = 'optional_gpu_diagnostic_unavailable'
    try:
        response = client.get(runtime_url+'/api/ps')
        response.raise_for_status()
        result['loaded_models'] = response.json()
    except (httpx.HTTPError, ValueError):
        result['loaded_models'] = None
        result['ps_error'] = 'optional_ps_diagnostic_unavailable'
    return result


def execute(mode, split, rows, api_url='http://127.0.0.1:5621', timeout=180,
            report=None, resume=None, retry_failed=False, protocol=None,
            client=None, baseline_fn=None, diagnostics=True, ollama_url=None):
    run_id = uuid.uuid4().hex
    path = Path(resume or report or ROOT/'reports'/f'{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}-{mode}-{split}-{run_id[:8]}.jsonl')
    current_hashes = hashes()
    frozen = json.loads(Path(protocol).read_text()) if protocol else None
    signature = digest(dict(mode=mode, split=split, planned_ids=[r['id'] for r in rows],
                            hashes=current_hashes, api_url=api_url, timeout=timeout,
                            protocol=digest(frozen) if frozen else None))
    if resume:
        events = read_events(path)
        header = next(e for e in events if e['kind'] == 'run_started')
        if header['signature'] != signature or any(e['kind'] == 'damaged_line' for e in events):
            raise ValueError('Cannot resume: changed configuration or damaged ledger')
        run_id = header['run_id']
        ledger = Ledger(path)
        ledger.append('run_resumed', run_id=run_id, retry_failed=retry_failed)
    else:
        ledger = Ledger(path, dict(run_id=run_id, mode=mode, split=split, planned_ids=[r['id'] for r in rows],
                                  signature=signature, file_sha256=current_hashes,
                                  api_url=api_url, client_timeout_seconds=timeout,
                                  protocol_sha256=digest(frozen) if frozen else None))
    print(str(path), flush=True)
    own_client = client is None
    try:
        client = client or httpx.Client(timeout=timeout, trust_env=False)
        if frozen and (frozen['file_sha256'] != current_hashes or frozen['planned_ids'] != [r['id'] for r in rows]):
            raise PreparationError('frozen_protocol_differs')
        if mode == 'live':
            metadata = prepare(client, api_url, ollama_url)
            identity = digest(dict(configuration=metadata['api']['configuration'], runtime=metadata['runtime'],
                                   model_digest=metadata['model']['digest']))
            previous = [e for e in read_events(path) if e['kind'] == 'metadata']
            if previous and previous[0]['identity'] != identity:
                raise PreparationError('resume_runtime_configuration_changed')
            if frozen and frozen['live_identity'] != identity:
                raise PreparationError('frozen_runtime_configuration_changed')
            ledger.append('metadata', identity=identity, **metadata)
        else:
            metadata = None
        if baseline_fn is None and mode == 'baseline':
            from .baseline import baseline
            from .data import Store
            store = Store()
            baseline_fn = lambda question: baseline(question, store)
        state = summary(read_events(path))
        for row in rows:
            row_id = row['id']
            if state['states'][row_id] != 'not_started' and not (retry_failed and state['states'][row_id] != 'completed_success'):
                continue
            previous = [e for e in read_events(path) if e['kind'] == 'attempt_started' and e['id'] == row_id]
            attempt_id = uuid.uuid4().hex
            ledger.append('attempt_started', id=row_id, attempt_id=attempt_id, attempt_number=len(previous)+1,
                          primary_attempt_id=previous[0]['attempt_id'] if previous else attempt_id,
                          diagnostic=bool(previous), question=row['question'], category=row['category'])
            tick = time.perf_counter()
            if mode == 'baseline':
                try:
                    status, result, error = 200, baseline_fn(row['question']), None
                except Exception:
                    status, result, error = None, None, 'baseline_execution_error'
            else:
                status, result, error = request_attempt(client, api_url, row['question'])
            check = checks(row, result or {}, status)
            if status == 200 and not check['schema'] and error is None:
                error = 'response_format_error'
            ledger.append('attempt_finished', id=row_id, attempt_id=attempt_id, attempt_number=len(previous)+1,
                          diagnostic=bool(previous), http_status=status, response=result,
                          response_available=result is not None, metrics_available=isinstance((result or {}).get('metrics'), dict),
                          error_kind=error, elapsed_seconds=round(time.perf_counter()-tick, 6),
                          checks=check, structured_pass=all(check.values()), text_factuality_pass=None)
            print(row_id, 'PASS' if all(check.values()) else 'FAIL', error or '', flush=True)
        if mode == 'live':
            try:
                after_metadata = prepare(client, api_url, ollama_url)
                after_identity = digest(dict(configuration=after_metadata['api']['configuration'],
                                             runtime=after_metadata['runtime'], model_digest=after_metadata['model']['digest']))
                ledger.append('identity_checked', verified=identity == after_identity, identity_after=after_identity)
            except PreparationError as exc:
                ledger.append('identity_checked', verified=False, reason=exc.reason)
            if diagnostics:
                ledger.append('optional_diagnostics', diagnostics=optional_diagnostics(client, metadata['api']['configuration']['ollama_url']))
        after = hashes()
        ledger.append('run_finished', file_sha256_after=after, identity_unchanged=after == current_hashes)
    except PreparationError as exc:
        ledger.append('preparation_failed', reason=exc.reason)
    except KeyboardInterrupt:
        ledger.append('run_interrupted', reason='keyboard_interrupt', in_flight_result='unknown_if_started')
    except Exception as exc:
        ledger.append('run_interrupted', reason='unexpected_'+type(exc).__name__, in_flight_result='unknown_if_started')
    finally:
        ledger.close()
        if own_client and client is not None:
            client.close()
    result = summary(read_events(path))
    Path(str(path)+'.summary.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return path, result

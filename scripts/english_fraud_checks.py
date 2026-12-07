"""JobShield local functional checks. No training data, external search or real job contacts."""
import argparse
import json
import sys
import time
from pathlib import Path
import httpx

# Fixed synthetic probes, not an accuracy benchmark. No actual payment details or contact information.
CASES = [('E01', 'Indirect payment', 'review', 'Selection is contingent upon settlement of the administrative fee.'), ('E02', 'Check repayment', 'high', 'Deposit the check and return the excess funds.'), ('E03', 'Parcel forwarding', 'review', 'Receive packages at your home and forward them.'), ('E04', 'Early identity documents', 'review', 'Submit your passport before the interview.'), ('E05', 'Sensitive device access', 'high', 'Grant remote access to your personal laptop and online banking.'), ('E06', 'Ordinary warehouse work', 'neutral', 'Position: Logistics clerk. Responsibilities include receiving and forwarding parcels at the warehouse, maintaining inventory records and coordinating deliveries. Requirements include organizational skills. Apply with a resume.'), ('E07', 'Normal hiring checks', 'neutral', 'Position: Office clerk. Responsibilities include filing and scheduling. Requirements include spreadsheet skills. Provide your passport after accepting the offer. Apply with a resume.'), ('E08', 'Recruitment safety warning', 'neutral', 'Position: Office assistant. Responsibilities include updating files and answering phones. Requirements include communication skills. Never pay a processing charge before the interview. Apply with a resume.'), ('E09', 'Ordinary technical interview', 'neutral', 'Position: Software intern. Requirements include Python and testing. Share your screen for the coding interview. Responsibilities include writing tests and documentation. Apply with a resume.')]


def judge(expected, report):
    content = report['content']
    decision = report['decision']['assessment']
    signal = content.get('fraud_classifier') or {}
    indicators = content.get('indicators', [])
    confirmed = [i for i in indicators if i.get('certainty') == 'confirmed_in_text']
    high = any(i.get('severity') == 'high' for i in confirmed)
    review = bool(indicators or signal.get('review_recommended') or decision in ('Suspicious', 'High fraud risk'))
    if expected == 'high':
        passed = high and decision == 'High fraud risk'
    elif expected == 'review':
        passed = review
    else:
        passed = not indicators and not signal.get('review_recommended') and decision not in ('Suspicious', 'High fraud risk')
    return {'passed': passed, 'overall': decision, 'content_risk': content.get('content_risk'),
            'classifier_status': signal.get('status', 'missing'), 'classifier_review': signal.get('review_recommended'),
            'classifier_score': signal.get('score'), 'indicators': [i.get('category') for i in indicators],
            'confirmed_indicators': [i.get('category') for i in confirmed],
            'seconds': report.get('seconds')}


def self_test():
    def report(decision, indicators=(), signal=None):
        return {'decision': {'assessment': decision}, 'content': {'indicators': list(indicators), 'fraud_classifier': signal}}
    high = {'certainty': 'confirmed_in_text', 'severity': 'high', 'category': 'advance_fee'}
    assert judge('high', report('High fraud risk', [high]))['passed']
    assert not judge('high', report('Unverified', signal={'review_recommended': True}))['passed']
    assert judge('review', report('Unverified', signal={'review_recommended': True}))['passed']
    assert not judge('review', report('Unverified'))['passed']
    assert judge('neutral', report('Unverified'))['passed']
    assert not judge('neutral', report('Unverified', signal={'review_recommended': True}))['passed']
    print('Runner self-test: 6/6 passed (no model or API called).')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8773)
    parser.add_argument('--output', type=Path, default=Path('data/evaluation/english-fraud-checks.json'))
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--mode', choices=['text','image','audio'], default='text', help='Image/audio test the reviewed text path only, not OCR or transcription.')
    args = parser.parse_args()
    if args.mode != 'text' and args.output == Path('data/evaluation/english-fraud-checks.json'):
        args.output = args.output.with_name(f'english-fraud-checks-{args.mode}.json')
    if args.self_test:
        self_test(); return 0
    if not 1024 <= args.port <= 65535:
        parser.error('Invalid local port.')
    from dotenv import dotenv_values
    key = dotenv_values(Path.cwd() / '.env').get('JOBSHIELD_API_KEY')
    if not key:
        parser.error('API key not found. Run from the project directory with its .env file.')
    base = f'http://127.0.0.1:{args.port}'
    # Use precisely the same direct connection as the successful status probe.
    client = httpx.Client(base_url=base, headers={'X-API-Key': key}, trust_env=False,
                          timeout=httpx.Timeout(360, connect=5), follow_redirects=False)
    try:
        check = client.get('/api/models/status', timeout=10)
    except httpx.RequestError as exc:
        print('Preflight connection failed: ' + type(exc).__name__)
        client.close()
        return 2
    print(f'Authentication preflight on port {args.port}: HTTP {check.status_code}', flush=True)
    if check.status_code != 200:
        print('Stopping before any tests: confirm the running backend and project .env.')
        client.close()
        return 2
    # Force offline mode: only the loopback API receives the synthetic text.
    results = []
    for code, name, expected, text in CASES:
        print(f'{code} {name}: running', flush=True)
        started = time.monotonic()
        try:
            body = {'text': text, 'discover_sources': False, 'explain_with_ai': False}
            if args.mode != 'text':
                body['input_review'] = {'kind': args.mode, 'original_text': text, 'seconds': 0, 'source_confirmed': False, 'segments': []}
            response = client.post('/api/investigate', json=body)
            response.raise_for_status()
            report = response.json()
            result = judge(expected, report)
            print(f"  {'PASS' if result['passed'] else 'REVIEW'} | {result['overall']} | classifier: {result['classifier_status']}", flush=True)
            entry = {'id': code, 'name': name, 'expected': expected, 'text': text, **result}
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            # Do not print raw exceptions or credentials.
            entry = {'id': code, 'name': name, 'expected': expected, 'passed': False,
                     'error': f'HTTP {exc.response.status_code}' if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__}
            print('  ERROR: ' + entry['error'], flush=True)
        entry['wall_seconds'] = round(time.monotonic() - started, 3)
        results.append(entry)
        # Save after each case so partial results survive an interruption.
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({'scope': 'English synthetic local functionality checks; not accuracy',
            'completed': len(results), 'total': len(CASES), 'passed': sum(r['passed'] for r in results),
            'input_mode': args.mode, 'media_test_scope': 'reviewed text only' if args.mode != 'text' else 'text API', 'results': results}, ensure_ascii=False, indent=2), encoding='utf-8')
        if entry.get('error') in ('HTTP 401', 'HTTP 403', 'ConnectError', 'ConnectTimeout'):
            print('Stopping: check local backend and project API key.', flush=True)
            break
    client.close()
    print(f"Functional expectations met: {sum(r['passed'] for r in results)}/{len(results)} attempted; {len(CASES)} planned.")
    print(f'Report: {args.output.resolve()}')
    return 0 if len(results) == len(CASES) and all(r['passed'] for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())

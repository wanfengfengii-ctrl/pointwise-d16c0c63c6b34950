import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from lesson.service import MuralHTTPServer, initialize_database


LESSON = 'wall-class'


class HttpFailure(Exception):
    def __init__(self, status, payload):
        super().__init__(f'HTTP {status}: {payload}')
        self.status = status
        self.code = payload['error']['code']


class Client:
    def __init__(self, port):
        self.base = f'http://127.0.0.1:{port}'
        self.opener = build_opener(ProxyHandler({}))

    def _send(self, request):
        try:
            with self.opener.open(request, timeout=10) as response:
                return json.load(response)
        except HTTPError as error:
            with error:
                raise HttpFailure(error.code, json.load(error)) from None

    def get(self, path, **query):
        return self._send(Request(f'{self.base}{path}?{urlencode(query)}'))

    def post(self, path, payload):
        body = json.dumps(payload).encode('utf-8')
        return self._send(Request(
            self.base + path, data=body, headers={'Content-Type': 'application/json'}, method='POST',
        ))


@contextmanager
def running_service(database, joint_policy='reserve_first_ack'):
    initialize_database(database)
    with MuralHTTPServer(database, 0, joint_policy=joint_policy) as server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        worker.start()
        try:
            yield Client(server.server_port)
        finally:
            server.shutdown()
            worker.join()


def lesson_input(lesson=LESSON):
    return {
        'lesson': lesson,
        'desks': ['A', 'B'],
        'layout': {'width': 6, 'height': 6, 'zones': [
            {'id': 'leaves', 'bounds': [0, 0, 3, 3]},
            {'id': 'border', 'bounds': [4, 0, 5, 5]},
        ]},
    }


def identity(desk, original, lesson=LESSON):
    return {'lesson': lesson, 'desk': desk, 'original': original}


def mark_input(desk, original, *, lesson=LESSON, stroke=None, reference=None):
    if stroke is None:
        stroke = {'kind': 'line', 'points': [[1, 1], [2, 2]]}
    return {**identity(desk, original, lesson), 'stroke': stroke, 'reference': reference}


def handout_input(handout, left, right, lesson=LESSON):
    return {'lesson': lesson, 'handout': handout, 'selected': {'left': left, 'right': right}}


def seed_day(client, b3_target='A2'):
    client.post('/lessons', lesson_input())
    client.post('/marks', mark_input('A', 'A1', stroke={'kind': 'line', 'points': [[0, 0], [1, 1]]}))
    client.post('/marks', mark_input('B', 'B1', stroke={'kind': 'line', 'points': [[0, 1], [1, 2]]}))
    client.post('/marks', mark_input('B', 'B2', stroke={'kind': 'line', 'points': [[1, 2], [2, 3]]}))
    client.get('/marks', **identity('B', 'B2'))
    client.post('/marks', mark_input('A', 'A2', reference=identity('B', 'B2')))
    client.get('/marks', **identity('A', 'A1'))
    client.get('/marks', **identity('A', 'A2'))
    client.post('/marks', mark_input('B', 'B3', reference=identity('A', b3_target), stroke={
        'kind': 'note', 'points': [[3, 2]], 'text': '沿叶脉收笔',
    }))
    client.post('/marks', mark_input('A', 'A3', stroke={'kind': 'line', 'points': [[4, 0], [4, 4]]}))
    client.post('/marks', mark_input('A', 'A4', stroke={'kind': 'line', 'points': [[5, 0], [5, 5]]}))


def deliver(client, desk, original):
    edition = client.get('/deliveries', **identity(desk, original))
    return client.post('/receipts', edition)


def deliver_first_batch(client):
    originals = ['A1', 'B1', 'B2', 'B3', 'A3']
    for original in originals:
        deliver(client, original[0], original)
    return originals


def plate_originals(handout):
    return [[mark['original'] for mark in plate['marks']] for plate in handout['plates']]


def run_demo(database):
    request = handout_input('intro', 'A1', 'B3')
    with running_service(database) as client:
        seed_day(client)
        arrived = deliver_first_batch(client)
        first = client.post('/handouts', request)
        if first['status'] != 'pending':
            raise AssertionError(f'Intro should wait for A2, got {first}')
        if client.get('/handouts', lesson=LESSON, handout='intro') != first:
            raise AssertionError('Pending query differed from the original request')

    with running_service(database) as client:
        pending_after_restart = client.get('/handouts', lesson=LESSON, handout='intro')
        if pending_after_restart != first:
            raise AssertionError('Restart changed the pending request')
        receipt = deliver(client, 'A', 'A2')
        intro = client.post('/handouts', request)
        if intro['status'] != 'issued':
            raise AssertionError(f'Intro should issue after A2 arrives, got {intro}')
        deliver(client, 'A', 'A4')
        if deliver(client, 'A', 'A2') != receipt:
            raise AssertionError('Resending A2 changed its receipt')

    with running_service(database) as client:
        old = client.get('/handouts', lesson=LESSON, handout='intro')
        if client.post('/handouts', request) != intro:
            raise AssertionError('Repeating the original selection changed its issue')
        later = client.post('/handouts', handout_input('later', 'A4', 'B3'))
        if later['status'] != 'issued' or later['issue_id'] == intro['issue_id']:
            raise AssertionError(f'Expected a separately issued later handout, got {later}')

    expected = {
        'first_status': 'pending', 'final_status': 'issued', 'ends': {'left': 'A2', 'right': 'B3'},
        'originals': [['A1', 'A2'], ['B1', 'B2', 'B3']],
    }
    actual = {
        'first_status': first['status'], 'final_status': intro['status'], 'ends': intro['ends'],
        'originals': plate_originals(intro),
    }
    downstream_expected = {
        'unchanged': True, 'later_ends': {'left': 'A4', 'right': 'B3'},
        'origins': ['A1', 'A2', 'B1', 'B2', 'B3'],
    }
    downstream_actual = {
        'unchanged': old == intro, 'later_ends': later['ends'],
        'origins': [entry['identity']['original'] for entry in old['origins']],
    }
    if actual != expected or downstream_actual != downstream_expected:
        raise AssertionError(f'Unexpected intro or later readings: {actual}, {downstream_actual}')
    record = {
        'case_id': 'I3.resume_after_restart',
        'input': {'selected': request['selected'], 'first_arrivals': arrived, 'supplement': receipt['identity']},
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': ['drawing/confirm.py', 'intake/edition.py', 'intake/receive.py', 'freeze/coverage.py',
                       'freeze/publish.py', 'reading/snapshot.py', 'reading/lookup.py'],
        'oracle': '手算 A1/B3 的显式前缀。B3 引用 A2，A2 引用已有的 B2。补 A2 即齐，无引用要求 A3 或 A4。',
    }
    print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=False, separators=(',', ':')))
    print(json.dumps({'intro': old, 'later': later}, ensure_ascii=False, sort_keys=True))


def main():
    with TemporaryDirectory(prefix='mural-demo-') as directory:
        run_demo(Path(directory) / 'lesson.sqlite3')


if __name__ == '__main__':
    main()

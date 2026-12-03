import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import HttpFailure, LESSON, deliver, handout_input, identity, lesson_input, mark_input, running_service


class MuralTestCase(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix='mural-test-')
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.database = self.directory / 'mural.sqlite3'
        self.servers = ExitStack()
        self.addCleanup(self.servers.close)
        self.restart()

    def restart(self):
        self.servers.close()
        self.client = self.servers.enter_context(running_service(self.database))

    def open_lesson(self, lesson=LESSON):
        return self.client.post('/lessons', lesson_input(lesson))

    def confirm(self, desk, original, **options):
        return self.client.post('/marks', mark_input(desk, original, **options))

    def export(self, desk, original, lesson=LESSON):
        return self.client.get('/deliveries', **identity(desk, original, lesson))

    def send(self, desk, original):
        return deliver(self.client, desk, original)

    def issue(self, handout, left, right):
        return self.client.post('/handouts', handout_input(handout, left, right))

    def read(self, handout):
        return self.client.get('/handouts', lesson=LESSON, handout=handout)

    def check_error(self, status, code, operation, *args, **kwargs):
        with self.assertRaises(HttpFailure) as caught:
            operation(*args, **kwargs)
        self.assertEqual(status, caught.exception.status)
        self.assertEqual(code, caught.exception.code)

from demo import identity, seed_day
from tests.support import MuralTestCase


class DrawingTests(MuralTestCase):
    def test_unknown_reference(self):
        self.open_lesson()
        self.open_lesson('other')
        self.confirm('A', 'X', lesson='other')
        self.confirm('B', 'B1')
        self.check_error(400, 'invalid_request', self.confirm, 'B', 'B2', reference=identity('A', 'X', 'other'))
        self.check_error(400, 'invalid_request', self.confirm, 'B', 'B2', reference=identity('A', 'X'))
        self.check_error(400, 'invalid_request', self.confirm, 'B', 'B2', reference=identity('B', 'B1'))
        self.check_error(404, 'mark_not_found', self.export, 'B', 'B2')
        self.assertEqual(2, self.confirm('B', 'B2')['sequence'])

    def test_preview_and_confirm(self):
        self.open_lesson()
        first = self.confirm('A', 'A1')
        second = self.confirm('A', 'A2')
        self.assertEqual(first, self.client.get('/marks', **identity('A', 'A1')))
        self.assertEqual(second, self.client.get('/marks', **identity('A', 'A2')))
        chosen = identity('A', 'A1')
        confirmed = self.confirm('B', 'B1', reference=chosen)
        self.assertEqual(chosen, confirmed['reference'])
        self.assertEqual(chosen, self.export('B', 'B1')['reference'])
        self.check_error(409, 'confirmation_conflict', self.confirm, 'B', 'B1', reference=identity('A', 'A2'))
        self.assertEqual(confirmed, self.confirm('B', 'B1', reference=chosen))
        self.assertIsNone(self.confirm('B', 'B2')['reference'])
        self.assertEqual(second, self.client.get('/marks', **identity('A', 'A2')))

    def test_chained_reference_export(self):
        seed_day(self.client)
        self.restart()
        adopted_a2 = self.export('B', 'B3')
        adopted_b2 = self.export('A', 'A2')
        self.assertEqual({'lesson': 'wall-class', 'desk': 'A', 'original': 'A2'}, adopted_a2['reference'])
        self.assertEqual({'lesson': 'wall-class', 'desk': 'B', 'original': 'B2'}, adopted_b2['reference'])
        self.assertEqual(3, adopted_a2['sequence'])
        self.assertEqual(2, adopted_b2['sequence'])
        self.assertIsNone(self.export('B', 'B2')['reference'])

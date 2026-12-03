from demo import lesson_input, mark_input
from tests.support import MuralTestCase


class LessonTests(MuralTestCase):
    def test_open_and_confirm(self):
        opened = self.open_lesson()
        self.assertEqual(opened, self.open_lesson())
        self.assertEqual(['A', 'B'], opened['desks'])
        self.assertEqual(lesson_input()['layout'], opened['layout'])
        self.assertTrue(opened['layout_id'].startswith('layout-'))
        mark = self.confirm('A', 'A1')
        self.assertEqual(1, mark['sequence'])
        self.assertTrue(mark['confirmation_id'].startswith('confirm-'))
        delivery = self.export('A', 'A1')
        self.assertEqual(1, delivery['version'])
        self.assertEqual(1, delivery['sequence'])
        self.assertEqual({'lesson': 'wall-class', 'desk': 'A', 'original': 'A1'}, delivery['identity'])
        self.assertEqual([[1, 1], [2, 2]], delivery['stroke']['points'])
        self.assertIsNone(delivery['reference'])

    def test_invalid_layout(self):
        opened = self.open_lesson()
        bad = lesson_input()
        bad['layout']['zones'][0]['bounds'] = [0, 0, 6, 3]
        self.check_error(400, 'invalid_request', self.client.post, '/lessons', bad)
        duplicate_desks = lesson_input('other')
        duplicate_desks['desks'] = ['A', 'A']
        self.check_error(400, 'invalid_request', self.client.post, '/lessons', duplicate_desks)
        self.check_error(404, 'lesson_not_found', self.confirm, 'A', 'M1', lesson='other')
        self.assertEqual(opened, self.open_lesson())
        self.assertEqual(1, self.confirm('A', 'A1')['sequence'])

    def test_valid_configuration_change(self):
        original = self.open_lesson()
        changed = lesson_input()
        changed['layout']['zones'][0]['bounds'] = [1, 0, 4, 3]
        self.check_error(409, 'lesson_conflict', self.client.post, '/lessons', changed)
        swapped = lesson_input()
        swapped['desks'].reverse()
        self.check_error(409, 'lesson_conflict', self.client.post, '/lessons', swapped)
        self.assertEqual(original, self.open_lesson())
        self.confirm('A', 'A1')
        self.send('A', 'A1')
        signed = self.issue('original-layout', 'A1', 0)
        self.assertEqual(original['layout'], signed['legend']['layout'])
        self.assertEqual(original['layout_id'], signed['legend']['layout_id'])

    def test_restart_preserves_layout(self):
        opened = self.open_lesson()
        self.confirm('A', 'A1')
        self.restart()
        self.assertEqual(opened, self.open_lesson())
        self.assertEqual(1, self.export('A', 'A1')['sequence'])
        self.assertEqual(2, self.confirm('A', 'A2')['sequence'])

    def test_all_points_in_bounds(self):
        self.open_lesson()
        self.check_error(400, 'invalid_request', self.confirm, 'A', 'A1', stroke={
            'kind': 'line', 'points': [[1, 1], [6, 1]],
        })
        self.check_error(404, 'mark_not_found', self.export, 'A', 'A1')
        self.check_error(400, 'invalid_request', self.confirm, 'A', 'A1', stroke={
            'kind': 'line', 'points': [[1, 1], [True, 2]],
        })
        mark = self.confirm('A', 'A1', stroke={'kind': 'line', 'points': [[1, 1], [5, 1]]})
        self.assertEqual(1, mark['sequence'])
        self.assertEqual([[1, 1], [5, 1]], self.export('A', 'A1')['stroke']['points'])

    def test_confirm_replay(self):
        self.open_lesson()
        payload = mark_input('A', 'A1')
        original = self.client.post('/marks', payload)
        payload.pop('reference')
        self.assertEqual(original, self.client.post('/marks', payload))
        changed = mark_input('A', 'A1', stroke={'kind': 'line', 'points': [[2, 2], [3, 3]]})
        self.check_error(409, 'confirmation_conflict', self.client.post, '/marks', changed)
        self.assertEqual(original['stroke'], self.export('A', 'A1')['stroke'])
        self.assertEqual(2, self.confirm('A', 'A2')['sequence'])

from demo import deliver_first_batch, identity, plate_originals, seed_day
from tests.support import MuralTestCase


class ReadingTests(MuralTestCase):
    def test_frozen_readback(self):
        seed_day(self.client)
        deliver_first_batch(self.client)
        a2_receipt = self.send('A', 'A2')
        first = self.issue('old', 'A1', 'B3')
        self.assertEqual('issued', first['status'])
        self.assertEqual({'left': 'A2', 'right': 'B3'}, first['ends'])
        self.assertEqual(first, self.read('old'))
        self.confirm('B', 'B4', stroke={'kind': 'note', 'points': [[5, 4]], 'text': '收边'})
        self.send('B', 'B4')
        self.send('A', 'A4')
        self.assertEqual(a2_receipt, self.send('A', 'A2'))
        self.restart()
        self.assertEqual(first, self.read('old'))
        self.assertEqual(first, self.issue('old', 'A1', 'B3'))

    def test_changed_selection(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        self.send('A', 'A1')
        fixed = self.issue('fixed', 'A1', 0)
        self.confirm('A', 'A2')
        self.send('A', 'A2')
        self.check_error(409, 'selection_conflict', self.issue, 'fixed', 'A2', 0)
        self.assertEqual(fixed, self.read('fixed'))
        self.check_error(404, 'handout_not_found', self.read, 'unknown')

    def test_pending_conflict(self):
        seed_day(self.client)
        deliver_first_batch(self.client)
        pending = self.issue('waiting', 'A1', 'B3')
        self.assertEqual('pending', pending['status'])
        self.restart()
        self.check_error(409, 'selection_conflict', self.issue, 'waiting', 'A1', 0)
        self.assertEqual(pending, self.read('waiting'))
        self.send('A', 'A2')
        signed = self.issue('waiting', 'A1', 'B3')
        self.assertEqual('issued', signed['status'])
        self.assertEqual({'left': 'A1', 'right': 'B3'}, signed['selected'])
        self.assertEqual({'left': 'A2', 'right': 'B3'}, signed['ends'])

    def test_new_handout(self):
        seed_day(self.client)
        deliver_first_batch(self.client)
        self.send('A', 'A2')
        earlier = self.issue('first', 'A1', 'B3')
        self.assertEqual({'left': 'A2', 'right': 'B3'}, earlier['ends'])
        self.send('A', 'A4')
        later = self.issue('second', 'A4', 'B3')
        self.assertEqual('issued', later['status'])
        self.assertNotEqual(earlier['issue_id'], later['issue_id'])
        self.assertEqual({'left': 'A4', 'right': 'B3'}, later['ends'])
        self.assertEqual([['A1', 'A2', 'A3', 'A4'], ['B1', 'B2', 'B3']], plate_originals(later))
        self.assertEqual(earlier, self.read('first'))
        self.assertEqual(later, self.read('second'))

    def test_original_order_and_origins(self):
        layout = self.open_lesson()
        self.confirm('A', 'M20', stroke={'kind': 'line', 'points': [[0, 0], [2, 2]]})
        self.confirm('A', 'M3', stroke={'kind': 'note', 'points': [[3, 2]], 'text': '转向'})
        self.send('A', 'M3')
        self.send('A', 'M20')
        self.issue('original-order', 'M3', 0)
        self.restart()
        signed = self.read('original-order')
        self.assertEqual([['M20', 'M3'], []], plate_originals(signed))
        self.assertEqual(layout['layout_id'], signed['legend']['layout_id'])
        self.assertEqual(layout['layout'], signed['legend']['layout'])
        self.assertEqual([
            {'side': 'left', 'sequence': 1, 'identity': {'lesson': 'wall-class', 'desk': 'A', 'original': 'M20'}},
            {'side': 'left', 'sequence': 2, 'identity': {'lesson': 'wall-class', 'desk': 'A', 'original': 'M3'}},
        ], signed['origins'])
        for mark, entry in zip(signed['plates'][0]['marks'], signed['origins'], strict=True):
            preview = self.client.get('/marks', **entry['identity'])
            self.assertEqual(mark['stroke'], preview['stroke'])
            self.assertEqual(mark['sequence'], preview['sequence'])
        self.assertEqual(2, self.client.get('/marks', **identity('A', 'M3'))['sequence'])

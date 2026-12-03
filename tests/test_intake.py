from copy import deepcopy

from demo import identity
from tests.support import MuralTestCase


class IntakeTests(MuralTestCase):
    def test_duplicate_and_conflict(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        delivery = self.export('A', 'A1')
        receipt = self.client.post('/receipts', delivery)
        self.assertEqual({'lesson': 'wall-class', 'desk': 'A', 'original': 'A1'}, receipt['identity'])
        self.assertEqual(1, receipt['sequence'])
        self.assertTrue(receipt['receipt_id'].startswith('receipt-'))
        self.restart()
        self.assertEqual(receipt, self.client.post('/receipts', delivery))
        changed = deepcopy(delivery)
        changed['stroke']['points'][1] = [3, 3]
        self.check_error(409, 'delivery_conflict', self.client.post, '/receipts', changed)
        self.assertEqual(receipt, self.client.post('/receipts', delivery))
        handout = self.issue('fixed-content', 'A1', 0)
        self.assertEqual([[1, 1], [2, 2]], handout['plates'][0]['marks'][0]['stroke']['points'])

    def test_same_original_across_desks(self):
        self.open_lesson()
        self.confirm('A', 'M7')
        self.confirm('B', 'M7', stroke={'kind': 'note', 'points': [[4, 3]], 'text': '接边'})
        first_a = self.send('A', 'M7')
        first_b = self.send('B', 'M7')
        self.assertNotEqual(first_a['receipt_id'], first_b['receipt_id'])
        self.assertEqual(first_a, self.send('A', 'M7'))
        self.assertEqual(first_b, self.send('B', 'M7'))
        signed = self.issue('two-M7', 'M7', 'M7')
        self.assertEqual({'left': 'M7', 'right': 'M7'}, signed['ends'])
        self.assertEqual([
            {'side': 'left', 'sequence': 1, 'identity': {'lesson': 'wall-class', 'desk': 'A', 'original': 'M7'}},
            {'side': 'right', 'sequence': 1, 'identity': {'lesson': 'wall-class', 'desk': 'B', 'original': 'M7'}},
        ], signed['origins'])
        self.assertEqual('line', signed['plates'][0]['marks'][0]['stroke']['kind'])
        self.assertEqual('接边', signed['plates'][1]['marks'][0]['stroke']['text'])

    def test_bad_delivery(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        delivery = self.export('A', 'A1')
        without_reference = deepcopy(delivery)
        without_reference.pop('reference')
        bad_inputs = (
            without_reference,
            {**delivery, 'version': True},
            {**delivery, 'sequence': 0},
            {**delivery, 'identity': identity('C', 'A1')},
            {**delivery, 'reference': identity('A', 'A2')},
            {**delivery, 'reference': identity('B', 'B1', 'other')},
            {**delivery, 'stroke': {'kind': 'line', 'points': [[1, 1], [8, 1]]}},
        )
        for invalid in bad_inputs:
            with self.subTest(invalid=invalid):
                self.check_error(400, 'invalid_request', self.client.post, '/receipts', invalid)
        self.check_error(404, 'lesson_not_found', self.client.post, '/receipts', {
            **delivery, 'identity': identity('A', 'A1', 'unknown'),
        })
        self.assertEqual('pending', self.issue('no-invalid-receipt', 'A1', 0)['status'])
        self.client.post('/receipts', delivery)
        self.assertEqual('issued', self.issue('no-invalid-receipt', 'A1', 0)['status'])

    def test_sequence_collision(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        first = self.send('A', 'A1')
        collision = {**self.export('A', 'A1'), 'identity': identity('A', 'different')}
        self.check_error(409, 'sequence_conflict', self.client.post, '/receipts', collision)
        self.assertEqual(first, self.send('A', 'A1'))
        self.assertEqual('pending', self.issue('unreceived-original', 'different', 0)['status'])

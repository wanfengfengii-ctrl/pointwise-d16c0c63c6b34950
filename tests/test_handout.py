from demo import (deliver_first_batch, handout_input, identity, plate_originals,
                  running_service, seed_day)
from tests.support import MuralTestCase


class HandoutTests(MuralTestCase):
    def assert_range(self, result, ends, originals):
        self.assertEqual('issued', result['status'])
        self.assertEqual(ends, result['ends'])
        self.assertEqual(ends, result['legend']['ends'])
        self.assertEqual(originals, plate_originals(result))

    def test_empty_peer(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        self.send('A', 'A1')
        signed = self.issue('left-only', 'A1', 0)
        self.assert_range(signed, {'left': 'A1', 'right': 0}, [['A1'], []])
        self.assertEqual(['A', 'B'], [plate['desk'] for plate in signed['plates']])
        self.assertEqual(['A1'], [entry['identity']['original'] for entry in signed['origins']])
        self.assert_range(self.issue('both-empty', 0, 0), {'left': 0, 'right': 0}, [[], []])

    def test_empty_peer_can_expand(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        self.confirm('B', 'B1', reference=identity('A', 'A1'))
        self.send('B', 'B1')
        self.assertEqual('pending', self.issue('right-with-reference', 0, 'B1')['status'])
        self.send('A', 'A1')
        self.assert_range(self.issue('right-with-reference', 0, 'B1'),
                          {'left': 'A1', 'right': 'B1'}, [['A1'], ['B1']])

    def test_reference_gap(self):
        seed_day(self.client)
        deliver_first_batch(self.client)
        pending = self.issue('joint', 'A1', 'B3')
        self.assertEqual('pending', pending['status'])
        self.assertNotIn('ends', pending)
        self.assertNotIn('issue_id', pending)
        self.assertEqual(pending, self.read('joint'))
        self.send('A', 'A2')
        result = self.issue('joint', 'A1', 'B3')
        self.assert_range(result, {'left': 'A2', 'right': 'B3'}, [['A1', 'A2'], ['B1', 'B2', 'B3']])
        self.assertEqual({'left': 'A1', 'right': 'B3'}, result['selected'])
        self.assertEqual(identity('A', 'A2'), result['plates'][1]['marks'][2]['reference'])
        self.assertEqual(identity('B', 'B2'), result['plates'][0]['marks'][1]['reference'])

    def test_selected_prefix_gap(self):
        self.open_lesson()
        for original in ('A1', 'A2', 'A3'):
            self.confirm('A', original)
        self.send('A', 'A3')
        self.send('A', 'A1')
        first = self.issue('prefix', 'A3', 0)
        self.assertEqual('pending', first['status'])
        self.assertEqual(first, self.issue('prefix', 'A3', 0))
        self.send('A', 'A2')
        self.assert_range(self.issue('prefix', 'A3', 0), {'left': 'A3', 'right': 0}, [['A1', 'A2', 'A3'], []])

    def test_prefix_member_reference(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        self.confirm('B', 'B1')
        self.confirm('B', 'B2')
        self.confirm('A', 'A2', reference=identity('B', 'B2'))
        self.confirm('A', 'A3')
        for desk, original in (('A', 'A1'), ('A', 'A2'), ('A', 'A3'), ('B', 'B1')):
            self.send(desk, original)
        self.assertEqual('pending', self.issue('interior', 'A3', 'B1')['status'])
        self.send('B', 'B2')
        self.assert_range(self.issue('interior', 'A3', 'B1'),
                          {'left': 'A3', 'right': 'B2'}, [['A1', 'A2', 'A3'], ['B1', 'B2']])

    def test_formal_vs_preview(self):
        seed_day(self.client)
        first_arrivals = deliver_first_batch(self.client)
        main_b3 = self.export('B', 'B3')
        self.assertEqual('pending', self.issue('compare', 'A1', 'B3')['status'])

        with running_service(self.directory / 'comparison.sqlite3') as control:
            seed_day(control, b3_target='A1')
            self.assertEqual(first_arrivals, deliver_first_batch(control))
            control_b3 = control.get('/deliveries', **identity('B', 'B3'))
            self.assertEqual(main_b3['stroke'], control_b3['stroke'])
            self.assertEqual(main_b3['sequence'], control_b3['sequence'])
            self.assertEqual(identity('A', 'A1'), control_b3['reference'])
            result = control.post('/handouts', handout_input('compare', 'A1', 'B3'))
            self.assert_range(result, {'left': 'A1', 'right': 'B3'}, [['A1'], ['B1', 'B2', 'B3']])

    def test_resume_after_restart(self):
        seed_day(self.client)
        deliver_first_batch(self.client)
        pending = self.issue('resume', 'A1', 'B3')
        self.assertEqual('pending', pending['status'])
        self.restart()
        self.assertEqual(pending, self.read('resume'))
        self.assertEqual(pending, self.issue('resume', 'A1', 'B3'))
        self.send('A', 'A2')
        signed = self.issue('resume', 'A1', 'B3')
        self.assert_range(signed, {'left': 'A2', 'right': 'B3'}, [['A1', 'A2'], ['B1', 'B2', 'B3']])
        self.restart()
        self.assertEqual(signed, self.read('resume'))
        self.assertEqual(signed, self.issue('resume', 'A1', 'B3'))

    def test_unreceived_selection_waits(self):
        self.open_lesson()
        self.confirm('A', 'A1')
        pending = self.issue('selected-in-transit', identity('A', 'A1'), 0)
        self.assertEqual('pending', pending['status'])
        self.send('A', 'A1')
        signed = self.issue('selected-in-transit', 'A1', 0)
        self.assert_range(signed, {'left': 'A1', 'right': 0}, [['A1'], []])

    def test_foreign_selection_rejected(self):
        self.open_lesson()
        self.open_lesson('other')
        self.confirm('A', 'A1', lesson='other')
        self.check_error(400, 'invalid_request', self.issue, 'wrong-course', identity('A', 'A1', 'other'), 0)
        self.check_error(400, 'invalid_request', self.issue, 'wrong-course', identity('B', 'B1'), 0)
        self.check_error(400, 'invalid_request', self.issue, 'wrong-course', False, 0)
        self.check_error(404, 'handout_not_found', self.read, 'wrong-course')

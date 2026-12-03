from copy import deepcopy

from demo import (
    HttpFailure,
    handout_input,
    identity,
    lesson_input,
    mark_input,
    plate_originals,
    running_service,
)
from joint.policy import CLAIM_AT_FORMATION
from tests.support import MuralTestCase

SEAM = 'seam-class'
RACE = 'seam-race'
JOINT = 'seam-1'
RACE_JOINT = 'race-1'
LEFT_STROKE = {'kind': 'line', 'points': [[0, 2], [2, 2]]}
RIGHT_STROKE = {'kind': 'line', 'points': [[2, 2], [4, 2]]}
DEFAULT_STROKE = {'kind': 'line', 'points': [[1, 1], [2, 2]]}


def registration(lesson=SEAM, joint=JOINT, left='A1', right='B1'):
    return {'lesson': lesson, 'joint': joint, 'left': left, 'right': right}


def acknowledgment(desk, stroke, *, lesson=SEAM, joint=JOINT, left='A1', right='B1'):
    return {**registration(lesson, joint, left, right), 'desk': desk, 'stroke': stroke}


def joint_binding(lesson=SEAM, joint=JOINT, left='A1', right='B1'):
    return {
        'joint': joint,
        'members': [identity('A', left, lesson), identity('B', right, lesson)],
    }


class JointRegistrationTests(MuralTestCase):
    def test_register_view_replay_and_conflicts(self):
        self.client.post('/lessons', lesson_input(SEAM))
        registered = self.client.post('/joint-marks', registration())
        self.assertEqual({
            'lesson': SEAM, 'joint': JOINT, 'left': 'A1', 'right': 'B1',
            'desks': ['A', 'B'], 'occupancy': 'reserve_first_ack',
            'status': 'pending', 'acknowledged': [], 'acks': [],
        }, {key: registered[key] for key in (
            'lesson', 'joint', 'left', 'right', 'desks', 'occupancy', 'status', 'acknowledged', 'acks')})
        self.assertEqual(registered, self.client.post('/joint-marks', registration()))
        self.assertEqual(registered, self.client.get('/joint-marks', lesson=SEAM, joint=JOINT))

        self.check_error(404, 'lesson_not_found', self.client.post, '/joint-marks',
                         registration(lesson='unknown-class'))
        self.check_error(404, 'joint_not_found', self.client.get, '/joint-marks',
                         lesson=SEAM, joint='missing')
        self.check_error(404, 'joint_not_found', self.client.post, '/joint-marks',
                         acknowledgment('A', LEFT_STROKE, joint='missing'))
        self.check_error(400, 'invalid_request', self.client.post, '/joint-marks',
                         {'lesson': SEAM, 'joint': JOINT})
        self.check_error(400, 'invalid_request', self.client.post, '/joint-marks',
                         {**registration(), 'desk': 'A'})
        self.check_error(400, 'invalid_request', self.client.post, '/joint-marks',
                         {**registration(joint='bad joint!')})

        self.check_error(409, 'joint_conflict', self.client.post, '/joint-marks',
                         registration(joint='other-1'))
        self.check_error(409, 'joint_conflict', self.client.post, '/joint-marks',
                         registration(left='A9'))

        occupied_lesson = 'seam-register'
        self.client.post('/lessons', lesson_input(occupied_lesson))
        self.client.post('/marks', mark_input('A', 'A1', lesson=occupied_lesson))
        self.check_error(409, 'joint_occupied', self.client.post, '/joint-marks',
                         registration(lesson=occupied_lesson, joint='late-1', left='A1', right='B9'))
        self.client.post('/marks', mark_input('B', 'B2', lesson=occupied_lesson))
        self.check_error(409, 'joint_occupied', self.client.post, '/joint-marks',
                         registration(lesson=occupied_lesson, joint='late-2', left='A9', right='B2'))

    def test_two_acks_form_at_formation_positions(self):
        self.client.post('/lessons', lesson_input(SEAM))
        self.client.post('/marks', mark_input('B', 'B0', lesson=SEAM))
        self.client.post('/joint-marks', registration())

        ack_a = self.client.post('/joint-marks', acknowledgment('A', LEFT_STROKE))
        self.assertTrue(ack_a['ack_id'].startswith('joint-ack-'))
        self.assertEqual(identity('A', 'A1', SEAM), ack_a['identity'])
        self.assertEqual(LEFT_STROKE, ack_a['stroke'])
        self.assertEqual(ack_a, self.client.post('/joint-marks', acknowledgment('A', LEFT_STROKE)))
        changed = acknowledgment('A', {'kind': 'line', 'points': [[1, 1], [3, 3]]})
        self.check_error(409, 'joint_ack_conflict', self.client.post, '/joint-marks', changed)

        # Before the second acknowledgment the left half is not a formal mark.
        self.check_error(404, 'mark_not_found', self.client.get, '/marks',
                         **identity('A', 'A1', SEAM))
        # Other originals still take ordinary in-desk positions.
        a2 = self.client.post('/marks', mark_input('A', 'A2', lesson=SEAM))
        self.assertEqual(1, a2['sequence'])
        # Under the published reserve convention the companion number is held.
        self.check_error(409, 'joint_conflict', self.client.post, '/marks',
                         mark_input('B', 'B1', lesson=SEAM))
        self.check_error(400, 'invalid_request', self.client.post, '/joint-marks',
                         acknowledgment('C', LEFT_STROKE))
        bad_stroke = acknowledgment('A', {'kind': 'line', 'points': [[0, 2]]})
        self.check_error(400, 'invalid_request', self.client.post, '/joint-marks', bad_stroke)
        self.check_error(409, 'joint_conflict', self.client.post, '/joint-marks',
                         acknowledgment('A', LEFT_STROKE, left='A2'))

        ack_b = self.client.post('/joint-marks', acknowledgment('B', RIGHT_STROKE))
        view = self.client.get('/joint-marks', lesson=SEAM, joint=JOINT)
        self.assertEqual('formed', view['status'])
        self.assertEqual(['A', 'B'], view['acknowledged'])
        self.assertEqual([ack_a, ack_b], view['acks'])
        self.assertEqual(2, view['members'][0]['sequence'])
        self.assertEqual(2, view['members'][1]['sequence'])

        self.assertEqual(2, self.client.get('/marks', **identity('A', 'A1', SEAM))['sequence'])
        self.assertEqual(RIGHT_STROKE,
                         self.client.get('/marks', **identity('B', 'B1', SEAM))['stroke'])
        # Ordinary confirmation of a formed member is refused even with identical text.
        self.check_error(409, 'joint_conflict', self.client.post, '/marks',
                         mark_input('A', 'A1', lesson=SEAM, stroke=LEFT_STROKE))
        # The acknowledged first receipt stays replayable after formation.
        self.assertEqual(ack_a, self.client.post('/joint-marks', acknowledgment('A', LEFT_STROKE)))

        edition_a1 = self.client.get('/deliveries', **identity('A', 'A1', SEAM))
        edition_b1 = self.client.get('/deliveries', **identity('B', 'B1', SEAM))
        edition_a2 = self.client.get('/deliveries', **identity('A', 'A2', SEAM))
        self.assertEqual(joint_binding(), edition_a1['joint'])
        self.assertEqual(joint_binding(), edition_b1['joint'])
        self.assertIsNone(edition_a2['joint'])


class JointDualDatabaseTests(MuralTestCase):
    def test_seam_sample_dual_db_pending_issue_and_restart(self):
        self.client.post('/lessons', lesson_input(SEAM))
        self.client.post('/marks', mark_input('B', 'B0', lesson=SEAM))
        self.client.post('/joint-marks', registration())
        self.client.post('/joint-marks', acknowledgment('A', LEFT_STROKE))
        self.client.post('/marks', mark_input('A', 'A2', lesson=SEAM))
        self.client.post('/joint-marks', acknowledgment('B', RIGHT_STROKE))

        editions = {
            original: self.client.get('/deliveries', **identity(original[0], original, SEAM))
            for original in ('A2', 'A1', 'B0', 'B1')
        }
        request = handout_input('seam-final', 'A1', 0, SEAM)

        with running_service(self.directory / 'print.sqlite3') as printer:
            printer.post('/lessons', lesson_input(SEAM))
            receipt_a2 = printer.post('/receipts', editions['A2'])
            receipt_a1 = printer.post('/receipts', editions['A1'])

            pending = printer.post('/handouts', request)
            self.assertEqual('pending', pending['status'])
            self.assertEqual(pending, printer.get('/handouts', lesson=SEAM, handout='seam-final'))

            # A plain same-number B1 cannot stand in for the joint companion.
            ordinary_b1 = deepcopy(editions['B1'])
            ordinary_b1.pop('joint')
            self.check_error(409, 'joint_cross_group', printer.post, '/receipts', ordinary_b1)
            self.assertEqual('pending', printer.post('/handouts', request)['status'])

            # The correct joint half arrives; B0 (sequence 1) is still in transit.
            receipt_b1 = printer.post('/receipts', editions['B1'])
            self.assertEqual('pending', printer.post('/handouts', request)['status'])

            receipt_b0 = printer.post('/receipts', editions['B0'])
            issued = printer.post('/handouts', request)
            self.assertEqual('issued', issued['status'])
            self.assertEqual({'left': 'A1', 'right': 'B1'}, issued['ends'])
            self.assertEqual([['A2', 'A1'], ['B0', 'B1']], plate_originals(issued))
            self.assertEqual(LEFT_STROKE, issued['plates'][0]['marks'][1]['stroke'])
            self.assertEqual(RIGHT_STROKE, issued['plates'][1]['marks'][1]['stroke'])
            self.assertEqual([
                {'side': 'left', 'sequence': 1, 'identity': identity('A', 'A2', SEAM)},
                {'side': 'left', 'sequence': 2, 'identity': identity('A', 'A1', SEAM)},
                {'side': 'right', 'sequence': 1, 'identity': identity('B', 'B0', SEAM)},
                {'side': 'right', 'sequence': 2, 'identity': identity('B', 'B1', SEAM)},
            ], issued['origins'])
            self.assertEqual([{
                'joint': JOINT,
                'members': [
                    {'identity': identity('A', 'A1', SEAM), 'receipt_id': receipt_a1['receipt_id']},
                    {'identity': identity('B', 'B1', SEAM), 'receipt_id': receipt_b1['receipt_id']},
                ],
            }], issued['joint_steps'])

            # Selecting the other half directly yields the same fixed step.
            right_request = handout_input('seam-right', 0, 'B1', SEAM)
            right_issued = printer.post('/handouts', right_request)
            self.assertEqual('issued', right_issued['status'])
            self.assertEqual(issued['joint_steps'], right_issued['joint_steps'])

            # First receipts are reclaimed by resending the same deliveries.
            self.assertEqual(receipt_a1, printer.post('/receipts', editions['A1']))
            self.assertEqual(receipt_b1, printer.post('/receipts', editions['B1']))
            self.assertEqual(issued, printer.get('/handouts', lesson=SEAM, handout='seam-final'))

        with running_service(self.directory / 'print.sqlite3') as printer:
            reloaded = printer.get('/handouts', lesson=SEAM, handout='seam-final')
            self.assertEqual(issued, reloaded)
            self.assertEqual(issued, printer.post('/handouts', request))
            self.assertEqual(receipt_a1, printer.post('/receipts', editions['A1']))
            self.assertEqual(receipt_b0, printer.post('/receipts', editions['B0']))


class JointPolicyRaceTests(MuralTestCase):
    def test_reserve_convention_rejects_ordinary_member_and_still_forms(self):
        self.client.post('/lessons', lesson_input(RACE))
        self.client.post('/joint-marks', registration(RACE, RACE_JOINT))
        ack_a = self.client.post('/joint-marks',
                                 acknowledgment('A', LEFT_STROKE, lesson=RACE, joint=RACE_JOINT))
        self.check_error(409, 'joint_conflict', self.client.post, '/marks',
                         mark_input('B', 'B1', lesson=RACE))
        self.client.post('/joint-marks',
                         acknowledgment('B', RIGHT_STROKE, lesson=RACE, joint=RACE_JOINT))
        view = self.client.get('/joint-marks', lesson=RACE, joint=RACE_JOINT)
        self.assertEqual('formed', view['status'])
        self.assertEqual(['A', 'B'], view['acknowledged'])
        self.assertEqual(ack_a, self.client.post(
            '/joint-marks', acknowledgment('A', LEFT_STROKE, lesson=RACE, joint=RACE_JOINT)))
        self.assertEqual(RIGHT_STROKE,
                         self.client.get('/marks', **identity('B', 'B1', RACE))['stroke'])
        self.assertEqual(1, self.client.get('/marks', **identity('A', 'A1', RACE))['sequence'])

    def test_claim_convention_allows_occupation_and_group_fails(self):
        database = self.directory / 'race-claim.sqlite3'
        with running_service(database, joint_policy=CLAIM_AT_FORMATION) as client:
            client.post('/lessons', lesson_input(RACE))
            client.post('/joint-marks', registration(RACE, RACE_JOINT))
            ack_a = client.post('/joint-marks',
                                acknowledgment('A', LEFT_STROKE, lesson=RACE, joint=RACE_JOINT))

            ordinary_b1 = client.post('/marks', mark_input('B', 'B1', lesson=RACE))
            self.assertEqual(1, ordinary_b1['sequence'])

            with self.assertRaises(HttpFailure) as caught:
                client.post('/joint-marks',
                            acknowledgment('B', RIGHT_STROKE, lesson=RACE, joint=RACE_JOINT))
            self.assertEqual(409, caught.exception.status)
            self.assertEqual('joint_disqualified', caught.exception.code)

            view = client.get('/joint-marks', lesson=RACE, joint=RACE_JOINT)
            self.assertEqual('pending', view['status'])
            self.assertEqual(['A'], view['acknowledged'])

            with self.assertRaises(HttpFailure) as missing:
                client.get('/marks', **identity('A', 'A1', RACE))
            self.assertEqual(404, missing.exception.status)

            ordinary_preview = client.get('/marks', **identity('B', 'B1', RACE))
            self.assertEqual(DEFAULT_STROKE, ordinary_preview['stroke'])

            # The successful left acknowledgment and the ordinary confirmation replay.
            self.assertEqual(ack_a, client.post(
                '/joint-marks', acknowledgment('A', LEFT_STROKE, lesson=RACE, joint=RACE_JOINT)))
            self.assertEqual(ordinary_b1,
                             client.post('/marks', mark_input('B', 'B1', lesson=RACE)))
            # The failed second acknowledgment stays deterministically rejected.
            with self.assertRaises(HttpFailure) as retry:
                client.post('/joint-marks',
                            acknowledgment('B', RIGHT_STROKE, lesson=RACE, joint=RACE_JOINT))
            self.assertEqual(409, retry.exception.status)


class JointCoverageAndReceiptTests(MuralTestCase):
    def test_group_waits_for_mate_then_prefix_sweep_includes_group(self):
        self.client.post('/lessons', lesson_input(SEAM))
        self.client.post('/joint-marks', registration())
        self.client.post('/joint-marks', acknowledgment('A', LEFT_STROKE))
        self.client.post('/joint-marks', acknowledgment('B', RIGHT_STROKE))
        self.client.post('/marks', mark_input(
            'A', 'A3', lesson=SEAM, stroke={'kind': 'line', 'points': [[4, 0], [4, 4]]}))

        edition_a1 = self.client.get('/deliveries', **identity('A', 'A1', SEAM))
        edition_b1 = self.client.get('/deliveries', **identity('B', 'B1', SEAM))
        edition_a3 = self.client.get('/deliveries', **identity('A', 'A3', SEAM))

        receipt_a1 = self.client.post('/receipts', edition_a1)
        waiting = self.client.post('/handouts', handout_input('group-wait', 'A1', 0, SEAM))
        self.assertEqual('pending', waiting['status'])

        receipt_b1 = self.client.post('/receipts', edition_b1)
        issued = self.client.post('/handouts', handout_input('group-wait', 'A1', 0, SEAM))
        self.assertEqual('issued', issued['status'])
        self.assertEqual({'left': 'A1', 'right': 'B1'}, issued['ends'])
        self.assertEqual([['A1'], ['B1']], plate_originals(issued))
        self.assertEqual([{
            'joint': JOINT,
            'members': [
                {'identity': identity('A', 'A1', SEAM), 'receipt_id': receipt_a1['receipt_id']},
                {'identity': identity('B', 'B1', SEAM), 'receipt_id': receipt_b1['receipt_id']},
            ],
        }], issued['joint_steps'])

        self.client.post('/receipts', edition_a3)
        swept = self.client.post('/handouts', handout_input('after-member', 'A3', 0, SEAM))
        self.assertEqual('issued', swept['status'])
        self.assertEqual({'left': 'A3', 'right': 'B1'}, swept['ends'])
        self.assertEqual([['A1', 'A3'], ['B1']], plate_originals(swept))
        self.assertEqual(issued['joint_steps'], swept['joint_steps'])

    def test_cross_group_receipt_conflicts_preserve_first_receipt(self):
        self.client.post('/lessons', lesson_input(SEAM))
        self.client.post('/joint-marks', registration())
        self.client.post('/joint-marks', acknowledgment('A', LEFT_STROKE))
        self.client.post('/joint-marks', acknowledgment('B', RIGHT_STROKE))
        edition_a1 = self.client.get('/deliveries', **identity('A', 'A1', SEAM))
        edition_b1 = self.client.get('/deliveries', **identity('B', 'B1', SEAM))

        # Ordinary same-number item received first keeps its first receipt.
        ordinary_b1 = deepcopy(edition_b1)
        ordinary_b1.pop('joint')
        ordinary_receipt = self.client.post('/receipts', ordinary_b1)
        self.check_error(409, 'delivery_conflict', self.client.post, '/receipts', edition_b1)
        self.assertEqual(ordinary_receipt, self.client.post('/receipts', ordinary_b1))

        # A second lesson group demonstrates the half-first masquerade rejection.
        cross = 'cross-class'
        self.client.post('/lessons', lesson_input(cross))
        self.client.post('/joint-marks', registration(cross, 'x-1', 'C1', 'D1'))
        self.client.post('/joint-marks', acknowledgment(
            'A', LEFT_STROKE, lesson=cross, joint='x-1', left='C1', right='D1'))
        self.client.post('/joint-marks', acknowledgment(
            'B', RIGHT_STROKE, lesson=cross, joint='x-1', left='C1', right='D1'))
        edition_c1 = self.client.get('/deliveries', **identity('A', 'C1', cross))
        edition_d1 = self.client.get('/deliveries', **identity('B', 'D1', cross))

        receipt_c1 = self.client.post('/receipts', edition_c1)
        plain_d1 = deepcopy(edition_d1)
        plain_d1.pop('joint')
        self.check_error(409, 'joint_cross_group', self.client.post, '/receipts', plain_d1)
        receipt_d1 = self.client.post('/receipts', edition_d1)
        self.assertTrue(receipt_d1['receipt_id'].startswith('receipt-'))
        self.assertEqual(receipt_c1, self.client.post('/receipts', edition_c1))

        # The same original delivered under a different combination is a conflict.
        other_combo = deepcopy(edition_c1)
        other_combo['joint']['joint'] = 'x-2'
        self.check_error(409, 'delivery_conflict', self.client.post, '/receipts', other_combo)
        self.assertEqual(receipt_c1, self.client.post('/receipts', edition_c1))

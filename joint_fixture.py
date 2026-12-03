"""Joint-mark workday fixture: dual-database seam replay and occupancy race.

Runs real HTTP against in-process services:

* ``verify_normal_transfer`` keeps the original ordinary dual-database comparison
  (ordinary marks, references, restart and old-handout readback);
* ``verify_joint_seam`` replays the JOINT_MARKS.md duty sample on two independent
  databases: split acknowledgments, formation-time sequence positions, pending
  gates, ordinary same-number rejection, restart readback and ``joint_steps``;
* ``verify_occupancy_race`` replays the same-config occupancy competition under
  both published conventions (``reserve_first_ack`` and
  ``claim_at_formation``).

Every stage raises AssertionError/HttpFailure on a mismatch; ``main`` exits
non-zero when any assertion fails.
"""
import json
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import (
    HttpFailure,
    handout_input,
    identity,
    lesson_input,
    mark_input,
    plate_originals,
    running_service,
)


LESSON = "seam-class"
RACE_LESSON = "seam-race"
JOINT = "seam-1"
RACE_JOINT = "race-1"
LEFT_STROKE = {"kind": "line", "points": [[0, 2], [2, 2]]}
RIGHT_STROKE = {"kind": "line", "points": [[2, 2], [4, 2]]}
DEFAULT_STROKE = {"kind": "line", "points": [[1, 1], [2, 2]]}


def expect(actual, expected, label=""):
    if actual != expected:
        raise AssertionError(f"Expected {expected!r}, got {actual!r} ({label})")


def expect_error(operation, status, code=None, label=""):
    try:
        operation()
    except HttpFailure as error:
        expect(error.status, status, f"error status {label}")
        if code is not None:
            expect(error.code, code, f"error code {label}")
        return error
    raise AssertionError(f"Expected HTTP {status} failure ({label})")


def scenario(record):
    print("POINTWISE_SCENARIO " + json.dumps(record, ensure_ascii=False, separators=(",", ":")))


def verify_normal_transfer(directory):
    """Original ordinary dual-DB comparison kept as the ordinary-path regression."""
    drawing_db = directory / "drawing.sqlite3"
    print_db = directory / "print.sqlite3"
    with running_service(drawing_db) as drawing:
        expect(drawing.get("/health"), {"status": "ready"})
        drawing.post("/lessons", lesson_input(LESSON))
        drawing.post("/marks", mark_input("A", "A2", lesson=LESSON))
        drawing.post("/marks", mark_input("B", "B0", lesson=LESSON))
        drawing.post("/marks", mark_input("A", "A1", lesson=LESSON, stroke=LEFT_STROKE))
        drawing.post("/marks", mark_input("B", "B1", lesson=LESSON, stroke=RIGHT_STROKE,
                                          reference=identity("A", "A1", LESSON)))
        editions = {
            original: drawing.get("/deliveries", **identity(original[0], original, LESSON))
            for original in ("A2", "A1", "B0", "B1")
        }

    left_request = handout_input("ordinary-left", "A1", 0, LESSON)
    right_request = handout_input("ordinary-right", 0, "B1", LESSON)
    with running_service(print_db) as printer:
        printer.post("/lessons", lesson_input(LESSON))
        printer.post("/receipts", editions["A2"])
        printer.post("/receipts", editions["A1"])
        left = printer.post("/handouts", left_request)
        expect(left["status"], "issued", "ordinary left-only handout")
        right_receipt = printer.post("/receipts", editions["B1"])
        waiting = printer.post("/handouts", right_request)
        expect(waiting["status"], "pending", "ordinary right waits for B0")

    with running_service(print_db) as printer:
        expect(printer.get("/handouts", lesson=LESSON, handout="ordinary-right"), waiting)
        expect(printer.post("/receipts", editions["B1"]), right_receipt)
        printer.post("/receipts", editions["B0"])
        right = printer.post("/handouts", right_request)
        expect(right["status"], "issued", "ordinary right handout after B0")
        expect(printer.get("/handouts", lesson=LESSON, handout="ordinary-left"), left)

    expect(plate_originals(left), [["A2", "A1"], []])
    expect(plate_originals(right), [["A2", "A1"], ["B0", "B1"]])
    expect(right["plates"][1]["marks"][1]["reference"], identity("A", "A1", LESSON))
    return {"left_status": left["status"], "right_status": right["status"],
            "right_originals": plate_originals(right)}


def _registration(lesson=LESSON, joint=JOINT, left="A1", right="B1"):
    return {"lesson": lesson, "joint": joint, "left": left, "right": right}


def _ack_body(desk, stroke, lesson=LESSON, joint=JOINT, left="A1", right="B1"):
    return {**_registration(lesson, joint, left, right), "desk": desk, "stroke": stroke}


def verify_joint_seam(directory):
    """The JOINT_MARKS duty sample: one joint group across two independent DBs."""
    drawing_db = directory / "joint-drawing.sqlite3"
    print_db = directory / "joint-print.sqlite3"

    with running_service(drawing_db) as drawing:
        expect(drawing.post("/lessons", lesson_input(LESSON))["desks"], ["A", "B"])
        # Ordinary B0 exists at the right desk before the group is registered.
        drawing.post("/marks", mark_input("B", "B0", lesson=LESSON))

        registered = drawing.post("/joint-marks", _registration())
        expect(registered["status"], "pending", "registration starts pending")
        expect(registered["occupancy"], "reserve_first_ack", "published convention")
        expect(registered["acknowledged"], [])
        expect(drawing.get("/joint-marks", lesson=LESSON, joint=JOINT), registered)

        ack_a = drawing.post("/joint-marks", _ack_body("A", LEFT_STROKE))
        expect(ack_a["identity"], identity("A", "A1", LESSON))
        expect_error(lambda: drawing.get("/marks", **identity("A", "A1", LESSON)),
                    404, "mark_not_found", "half ack is not a formal mark")

        # An ordinary non-member original still takes the left desk's first sequence.
        a2 = drawing.post("/marks", mark_input("A", "A2", lesson=LESSON))
        expect(a2["sequence"], 1, "A2 takes left sequence 1 before formation")

        ack_b = drawing.post("/joint-marks", _ack_body("B", RIGHT_STROKE))
        view = drawing.get("/joint-marks", lesson=LESSON, joint=JOINT)
        expect(view["status"], "formed", "both acks form the group")
        expect(view["acknowledged"], ["A", "B"])
        expect([member["sequence"] for member in view["members"]], [2, 2],
               "joint marks take formation-time positions after A2/B0")
        expect(drawing.post("/joint-marks", _ack_body("A", LEFT_STROKE)), ack_a,
               "first ack re-claim with original params")

        editions = {
            original: drawing.get("/deliveries", **identity(original[0], original, LESSON))
            for original in ("A2", "A1", "B0", "B1")
        }
        expect(editions["A1"]["joint"], editions["B1"]["joint"], "both halves share binding")
        expect(editions["A1"]["joint"]["joint"], JOINT)
        expect(editions["A2"]["joint"], None)
        expect(editions["B0"]["joint"], None)

    # The drawing station is now stopped; the printing office works from receipts alone.
    handout_request = handout_input("seam-final", "A1", 0, LESSON)
    with running_service(print_db) as printer:
        printer.post("/lessons", lesson_input(LESSON))
        receipt_a2 = printer.post("/receipts", editions["A2"])
        receipt_a1 = printer.post("/receipts", editions["A1"])

        pending = printer.post("/handouts", handout_request)
        expect(pending["status"], "pending", "A1 selected without mate receipt")
        expect(printer.get("/handouts", lesson=LESSON, handout="seam-final"), pending)

        # A plain same-number B1 delivery cannot fill the missing companion.
        ordinary_b1 = deepcopy(editions["B1"])
        ordinary_b1.pop("joint")
        expect_error(lambda: printer.post("/receipts", ordinary_b1),
                     409, "joint_cross_group", "ordinary same-number companion rejected")
        expect(printer.post("/handouts", handout_request)["status"], "pending")

        # The correct joint half arrives; B0 (right sequence 1) is still in transit.
        receipt_b1 = printer.post("/receipts", editions["B1"])
        expect(printer.post("/handouts", handout_request)["status"], "pending",
               "B1 present but B0 prefix missing")

        receipt_b0 = printer.post("/receipts", editions["B0"])
        issued = printer.post("/handouts", handout_request)
        expect(issued["status"], "issued", "issue after B0 closes the prefix")
        expect(issued["ends"], {"left": "A1", "right": "B1"})
        expect(plate_originals(issued), [["A2", "A1"], ["B0", "B1"]])
        expected_steps = [{
            "joint": JOINT,
            "members": [
                {"identity": identity("A", "A1", LESSON), "receipt_id": receipt_a1["receipt_id"]},
                {"identity": identity("B", "B1", LESSON), "receipt_id": receipt_b1["receipt_id"]},
            ],
        }]
        expect(issued["joint_steps"], expected_steps, "one redo step with both receipt sources")
        expect(issued["origins"], [
            {"side": "left", "sequence": 1, "identity": identity("A", "A2", LESSON)},
            {"side": "left", "sequence": 2, "identity": identity("A", "A1", LESSON)},
            {"side": "right", "sequence": 1, "identity": identity("B", "B0", LESSON)},
            {"side": "right", "sequence": 2, "identity": identity("B", "B1", LESSON)},
        ])
        expect(printer.post("/receipts", editions["A1"]), receipt_a1, "A1 first receipt replay")
        expect(printer.get("/handouts", lesson=LESSON, handout="seam-final"), issued)

    with running_service(print_db) as printer:
        reloaded = printer.get("/handouts", lesson=LESSON, handout="seam-final")
        expect(reloaded, issued, "signed handout survives print-database restart")
        expect(printer.post("/handouts", handout_request), issued, "original params re-claim the fixed issue")
        expect(printer.post("/receipts", editions["B1"]), receipt_b1)
        expect(printer.post("/receipts", editions["B0"]), receipt_b0)

    scenario({
        "case_id": "J1.seam_joint_dual_db",
        "input": {
            "lesson": LESSON, "joint": JOINT, "members": {"left": "A1", "right": "B1"},
            "timeline": ["B0 ordinary seq1", "register", "A ack", "A2 ordinary seq1", "B ack forms",
                         "print receives A2,A1", "A1/0 pending", "ordinary B1 409",
                         "joint B1 arrives (B0 missing) pending", "B0 arrives", "issue", "restart"],
        },
        "expected": {
            "final_status": "issued", "ends": {"left": "A1", "right": "B1"},
            "plate_originals": [["A2", "A1"], ["B0", "B1"]],
            "joint_steps": expected_steps,
            "ordinary_same_number_b1": 409,
            "restart_readback_equal": True,
        },
        "actual": {
            "final_status": issued["status"], "ends": issued["ends"],
            "plate_originals": plate_originals(issued), "joint_steps": issued["joint_steps"],
            "restart_readback_equal": reloaded == issued,
        },
        "oracle": "两份认可齐备才同时成正式笔并按成立时取台内序位；印务库仅凭本库带合笔绑定的实收定格；"
                  "普通同号件按串组拒收且不能充伴；B0 前缀齐后按原参签 A1/B1，两笔在 joint_steps 同列一个复做步骤。",
    })
    return {"issued": issued, "reloaded_equal": reloaded == issued}


def verify_occupancy_race(directory):
    """Replay the number-occupancy competition under both unified conventions."""
    race_reg = _registration(RACE_LESSON, RACE_JOINT)

    # Convention A: the first acknowledgment reserves both original numbers.
    reserve_db = directory / "race-reserve.sqlite3"
    with running_service(reserve_db) as client:
        client.post("/lessons", lesson_input(RACE_LESSON))
        client.post("/joint-marks", race_reg)
        ack_a_body = _ack_body("A", LEFT_STROKE, RACE_LESSON, RACE_JOINT)
        ack_a = client.post("/joint-marks", ack_a_body)
        expect_error(lambda: client.post("/marks", mark_input("B", "B1", lesson=RACE_LESSON)),
                     409, "joint_conflict", "reserve convention refuses ordinary B1")
        client.post("/joint-marks", _ack_body("B", RIGHT_STROKE, RACE_LESSON, RACE_JOINT))
        view = client.get("/joint-marks", lesson=RACE_LESSON, joint=RACE_JOINT)
        expect(view["status"], "formed", "reserve race still forms after the rejected ordinary attempt")
        expect(view["occupancy"], "reserve_first_ack")
        expect(client.post("/joint-marks", ack_a_body), ack_a, "left ack first receipt replay")
        b1 = client.get("/marks", **identity("B", "B1", RACE_LESSON))
        expect(b1["stroke"], RIGHT_STROKE, "the joint stroke won B1, not the ordinary attempt")
        reserve_outcome = {
            "convention": "reserve_first_ack",
            "ordinary_b1_after_first_ack": {"status": 409, "code": "joint_conflict"},
            "group_status": "formed",
            "left_ack_replayed": True,
            "b1_stroke_points": b1["stroke"]["points"],
        }

    # Convention B: numbers stay ordinary-confirmable until formation; occupation
    # disqualifies the whole group and the first half never becomes a member.
    claim_db = directory / "race-claim.sqlite3"
    with running_service(claim_db, joint_policy="claim_at_formation") as client:
        client.post("/lessons", lesson_input(RACE_LESSON))
        client.post("/joint-marks", race_reg)
        ack_a_body = _ack_body("A", LEFT_STROKE, RACE_LESSON, RACE_JOINT)
        ack_a = client.post("/joint-marks", ack_a_body)
        ordinary_b1 = client.post("/marks", mark_input("B", "B1", lesson=RACE_LESSON))
        expect(ordinary_b1["sequence"], 1, "claim convention accepts ordinary B1")
        ack_b_body = _ack_body("B", RIGHT_STROKE, RACE_LESSON, RACE_JOINT)
        expect_error(lambda: client.post("/joint-marks", ack_b_body),
                     409, "joint_disqualified", "formation fails when a member number is occupied")
        view = client.get("/joint-marks", lesson=RACE_LESSON, joint=RACE_JOINT)
        expect(view["status"], "pending", "failed group stays pending")
        expect(view["acknowledged"], ["A"], "only the first ack is recorded")
        expect_error(lambda: client.get("/marks", **identity("A", "A1", RACE_LESSON)),
                     404, "mark_not_found", "A1 never becomes a formal group member")
        ordinary_preview = client.get("/marks", **identity("B", "B1", RACE_LESSON))
        expect(ordinary_preview["stroke"], DEFAULT_STROKE, "ordinary B1 confirmation stands")
        expect(client.post("/joint-marks", ack_a_body), ack_a, "left successful ack re-claimable")
        expect_error(lambda: client.post("/joint-marks", ack_b_body),
                     409, "joint_disqualified", "failed second ack is deterministically retry-rejected")
        claim_outcome = {
            "convention": "claim_at_formation",
            "ordinary_b1_after_first_ack": {"status": 200, "sequence": 1},
            "formation": {"status": 409, "code": "joint_disqualified"},
            "group_status": "pending",
            "acknowledged": ["A"],
            "a1_formal_member": False,
            "left_ack_replayed": True,
        }

    scenario({
        "case_id": "J2.occupancy_race_both_conventions",
        "input": {"lesson": RACE_LESSON, "joint": RACE_JOINT,
                  "sequence": ["left A first ack", "ordinary confirm B1", "right B ack"]},
        "expected": {
            "reserve_first_ack": {"ordinary_b1": 409, "group": "formed"},
            "claim_at_formation": {"ordinary_b1": 200, "group": "not_formed", "a1_formal": False},
            "both_conventions_replay_left_ack": True,
        },
        "actual": {"reserve_first_ack": reserve_outcome, "claim_at_formation": claim_outcome},
        "oracle": "JOINT_MARKS.md 值班样例占号竞争段：首认保留两号则普通同号 409 且可成组；"
                  "成组时取号则普通 B1 受理、整组失格、A1 不成组员；两种口径左台首执均可原参复领。",
    })
    return {"reserve": reserve_outcome, "claim": claim_outcome}


def main():
    try:
        with TemporaryDirectory(prefix="mural-joint-fixture-") as directory:
            directory = Path(directory)
            normal = verify_normal_transfer(directory)
            seam = verify_joint_seam(directory)
            race = verify_occupancy_race(directory)
        summary = {
            "result": "PASS",
            "normal_dual_db": normal,
            "joint_seam": {"issued_status": seam["issued"]["status"],
                           "restart_readback_equal": seam["reloaded_equal"]},
            "occupancy_race": race,
        }
        print("JOINT_FIXTURE_SUMMARY " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as error:  # noqa: BLE001 - the demo must report any assertion failure
        print(f"JOINT_FIXTURE_FAILED {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

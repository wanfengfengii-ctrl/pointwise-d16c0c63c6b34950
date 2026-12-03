import json
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import handout_input, identity, lesson_input, mark_input, plate_originals, running_service


LESSON = "seam-class"
LEFT_STROKE = {"kind": "line", "points": [[0, 2], [2, 2]]}
RIGHT_STROKE = {"kind": "line", "points": [[2, 2], [4, 2]]}


def expect(actual, expected):
    if actual != expected:
        raise AssertionError(f"Expected {expected!r}, got {actual!r}")


def verify_normal_transfer(directory):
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
        expect(left["status"], "issued")
        right_receipt = printer.post("/receipts", editions["B1"])
        waiting = printer.post("/handouts", right_request)
        expect(waiting["status"], "pending")

    with running_service(print_db) as printer:
        expect(printer.get("/handouts", lesson=LESSON, handout="ordinary-right"), waiting)
        expect(printer.post("/receipts", editions["B1"]), right_receipt)
        printer.post("/receipts", editions["B0"])
        right = printer.post("/handouts", right_request)
        expect(right["status"], "issued")
        expect(printer.get("/handouts", lesson=LESSON, handout="ordinary-left"), left)

    expect(plate_originals(left), [["A2", "A1"], []])
    expect(plate_originals(right), [["A2", "A1"], ["B0", "B1"]])
    expect(right["plates"][1]["marks"][1]["reference"], identity("A", "A1", LESSON))
    return {"left": left, "waiting_for_B0": waiting, "right": right}


def main():
    with TemporaryDirectory(prefix="mural-joint-fixture-") as directory:
        result = verify_normal_transfer(Path(directory))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

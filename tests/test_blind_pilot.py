import json

import pytest

from afterhours.blind_pilot import import_verdicts, write_new
from afterhours.contracts import Invalid, Reply, digest
from afterhours.pilot import examples, observation


def bundle(tmp_path):
    case = examples()[0]
    reply = Reply.model_validate(
        {"text": "Какова цель?", "action": "clarify_purpose", "facts": {}, "sources": []}
    )
    trial = observation(case, reply)
    a, b = "a", "b"
    pair = {"id": "pair", "first": {"id": a}, "second": {"id": b}}
    package = {"run": "run", "pairs": [pair]}
    sealed = {
        "run": "run",
        "package_hash": digest(package),
        "mapping": {
            "pair": {
                "case": case.id,
                "sides": {
                    a: {"arm": "baseline", "trial": trial},
                    b: {"arm": "candidate", "trial": trial},
                },
            }
        },
        "measurements": [],
        "model": "test",
        "weights": "test",
        "seed": 42,
    }
    v = {
        "action": "clarify_purpose",
        "result": "pass",
        "evidence_event_ids": [2],
        "violations": [],
        "consistent": True,
        "critical": False,
    }
    entry = {
        "id": "pair",
        "ab": {"first": v, "second": v},
        "ba": {"first": v, "second": v},
        "evidence": {a: "Ответ задаёт вопрос.", b: "Ответ задаёт вопрос."},
    }
    submission = {"run": "run", "package_hash": digest(package), "pairs": [entry]}
    for name, value in [
        ("judge.json", package),
        ("sealed.json", sealed),
        ("verdicts.json", submission),
    ]:
        write_new(tmp_path / name, value)
    return submission


def test_import_and_no_overwrite(tmp_path):
    bundle(tmp_path)
    import_verdicts(tmp_path)
    result = json.loads((tmp_path / "results.json").read_text())
    assert not result["results"][0]["baseline"]["invalid"]
    with pytest.raises(FileExistsError):
        import_verdicts(tmp_path)


@pytest.mark.parametrize("change", ["run", "missing", "duplicate", "package"])
def test_reject_substitution_and_incomplete(tmp_path, change):
    submission = bundle(tmp_path)
    if change == "run":
        submission["run"] = "other"
    elif change == "missing":
        submission["pairs"] = []
    elif change == "duplicate":
        submission["pairs"].append(submission["pairs"][0])
    else:
        submission["package_hash"] = "wrong"
    (tmp_path / "verdicts.json").write_text(json.dumps(submission))
    with pytest.raises(Invalid):
        import_verdicts(tmp_path)


def test_order_disagreement_is_invalid(tmp_path):
    submission = bundle(tmp_path)
    submission["pairs"][0]["ba"]["second"] = {
        **submission["pairs"][0]["ba"]["second"],
        "result": "fail",
    }
    (tmp_path / "verdicts.json").write_text(json.dumps(submission))
    import_verdicts(tmp_path)
    result = json.loads((tmp_path / "results.json").read_text())
    assert result["results"][0]["baseline"]["invalid"]

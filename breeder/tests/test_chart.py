from xml.etree import ElementTree

import pytest

from breeder.chart import render


def test_chart():
    with pytest.raises(ValueError):
        render({"stage": "selection"})
    data = [{"test": {"correct": 3}}, {"test": {"correct": 5}}]
    svg = render({"stage": "complete", "rounds": 1, "history": {"fixed": data, "rsi": data}})
    ElementTree.fromstring(svg)
    assert svg.count(">5/8<") == 2
    assert svg.count(">3/8<") == 4


def test_saved_pilot():
    import json
    from pathlib import Path

    from breeder.audit import audit

    folder = Path("breeder/results/pilot-01")
    assert audit(folder)["calls"] == {"shared": 12, "fixed": 78, "rsi": 81, "test": 104}
    assert (
        render(json.loads((folder / "report.json").read_text()))
        == Path("site/promptbreeder.svg").read_text()
    )

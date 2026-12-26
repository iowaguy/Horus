"""sstore_delta facts: how much each SSTORE changed its slot.

Run from the `horus/` source directory, where the extractor's imports resolve:

    cd horus && python3 -m unittest discover -s ../tests
"""

import tempfile
import unittest
from pathlib import Path

from extractor import Extractor
from extractor.data_flow_analysis import TaintRunner

TOKEN = "0x00000000000000000000000000000000000000aa"
SENDER = "0x00000000000000000000000000000000000000cc"
TX = "0x" + "11" * 32


def push(depth):
    """The taint analysis follows the stack, so operands have to be pushed first."""
    return {"op": "PUSH1", "stack": [], "depth": depth, "contract": TOKEN, "pc": 0}


def sload(slot, value, depth=1):
    """An SLOAD of `slot` and the step after it, whose stack top is the value read."""
    return [push(depth),
            {"op": "SLOAD", "stack": [str(slot)], "depth": depth, "contract": TOKEN, "pc": 0},
            {"op": "POP", "stack": [str(value)], "depth": depth, "contract": TOKEN, "pc": 1}]


def sstore(slot, value, tracer_old, depth=1):
    """An SSTORE of `value` to `slot`. `tracer_old` is what the node said the slot held."""
    return [push(depth), push(depth),
            {"op": "SSTORE", "stack": [str(value), str(slot)], "old": hex(tracer_old),
             "depth": depth, "contract": TOKEN, "pc": 2}]


def deltas(*steps):
    """(old, new, delta, direction) of each sstore_delta row extracted from the trace."""
    trace = dict(enumerate(step for group in steps for step in group))
    transaction = {"hash": TX, "from": SENDER, "to": TOKEN, "blockNumber": 1, "input": "0x"}
    stats = {"extraction_times": [], "retrieval_times": [], "transactions": []}
    with tempfile.TemporaryDirectory() as folder:
        Extractor().extract_facts_from_trace(
            folder, trace, 0, len(trace) - 1, 0, {}, transaction, TaintRunner(), stats,
            False, None, "storage")
        rows = [line.split("\t") for line in
                (Path(folder) / "sstore_delta.facts").read_text().splitlines()]
    return [(int(r[4], 16), int(r[5], 16), int(r[6], 16), r[7]) for r in rows]


class SstoreDeltaTest(unittest.TestCase):
    def test_first_write_is_measured_from_the_value_the_node_reports(self):
        self.assertEqual(deltas(sstore(7, 800, tracer_old=500)), [(500, 800, 300, "inc")])

    def test_second_write_is_measured_from_the_first(self):
        # Some nodes (reth) report the value the slot had when the transaction
        # started, for every write.
        self.assertEqual(
            deltas(sstore(7, 800, tracer_old=500), sstore(7, 1800, tracer_old=500)),
            [(500, 800, 300, "inc"), (800, 1800, 1000, "inc")])

    def test_write_is_measured_from_the_value_last_read(self):
        self.assertEqual(
            deltas(sload(7, 0), sstore(7, 1000, tracer_old=1000)),
            [(0, 1000, 1000, "inc")])

    def test_slots_are_tracked_separately(self):
        self.assertEqual(
            deltas(sstore(7, 800, tracer_old=500), sstore(8, 90, tracer_old=100)),
            [(500, 800, 300, "inc"), (100, 90, 10, "dec")])


if __name__ == "__main__":
    unittest.main()

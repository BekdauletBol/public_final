"""Regression test: rule nesting must hold when a foot anchor touches the zone boundary."""
import itertools
import random

from publicsafe.core.models import Detection
from publicsafe.core.rules import ZonePolygon, check_invariants, compute_all_rules


def test_anchor_on_vertex_keeps_nesting():
    zone = ZonePolygon([(0.0, 0.5), (0.3, 0.5), (0.3, 0.9), (0.0, 0.9)], 100, 100)
    det = Detection((30.0, 20.0, 50.0, 50.0), 0.9)  # bottom-left corner == zone vertex (30, 50)
    hits, _ = compute_all_rules([det], zone)
    assert check_invariants(hits) == []


def test_random_boundary_contacts_keep_nesting():
    rng = random.Random(0)
    zone = ZonePolygon([(0.2, 0.4), (0.8, 0.4), (0.9, 0.9), (0.1, 0.9)], 100, 100)
    xs = [10, 20, 30, 50, 70, 80, 90]
    for x1, x2 in itertools.combinations(xs, 2):
        for y2 in (40.0, 90.0, 60.0):
            det = Detection((float(x1), y2 - rng.uniform(5, 30), float(x2), y2), 0.9)
            hits, _ = compute_all_rules([det], zone)
            assert check_invariants(hits) == []

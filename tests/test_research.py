"""Small analytical checks against hand-computable scenes."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from sec_4_2_spatial_scene_retrieval.retrieval import ranks
from sec_4_3_representation_analysis.similarity import expected_difference
from sec_4_1_experimental_setup.selection import evaluate_selection_candidate, qualifies_patience_reset


def test_ties_and_nonlocal_boundary():
    xy = np.array([[0, 0], [1999, 0], [2000, 0], [5000, 0]])
    x = np.tile([1.0, 0], (4, 1))
    frame = pd.concat(ranks(x, xy, pd.Index(list("abcd")), 1, 2000))
    assert not (frame["query"] == frame.candidate).any()
    assert frame.loc[frame["query"] == "a", "candidate"].tolist() == ["b", "c"]


def test_random_expectations_use_the_eligible_population():
    values = np.array([[0], [2], [6], [np.nan]])
    xy = np.array([[0, 0], [10, 0], [2000, 0], [3000, 0]])
    means = np.vstack(list(expected_difference(values, xy, 2000)))
    np.testing.assert_allclose(means[0], [4, 6])
    assert np.isnan(means[-1]).all()


def test_tiebreak_does_not_reset_patience():
    best = dict(completed_epoch=5, validation_retrieval_loss=0.3, mean_source_separation_margin=0.2)
    candidate = dict(completed_epoch=10, validation_retrieval_loss=0.30001, mean_source_separation_margin=0.3)
    assert evaluate_selection_candidate(candidate, best, 1e-4)[0]
    assert not qualifies_patience_reset(candidate, best, 1e-4)

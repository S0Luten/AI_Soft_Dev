from services.progress import StepEstimate


def test_estimate_ignores_startup_wait_and_expires_after_progress_stalls():
    estimate = StepEstimate()
    estimate.observe(1, 10, 70)
    assert estimate.remaining(70) is None
    estimate.observe(3, 10, 74)
    assert estimate.remaining(74) == 14
    assert estimate.remaining(77) == 11
    estimate.observe(3, 10, 78)
    assert estimate.remaining(85) is None


def test_estimate_drops_previous_rate_on_new_step_sequence():
    estimate = StepEstimate()
    estimate.observe(1, 10, 4)
    estimate.observe(3, 10, 5)
    assert estimate.remaining(5) == 4
    estimate.observe(10, 10, 9)
    assert estimate.remaining(9) is None
    estimate.observe(1, 10, 20)
    assert estimate.remaining(20) is None

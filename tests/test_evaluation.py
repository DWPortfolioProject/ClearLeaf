from evaluation.run import percentile

def test_empirical_p95():
    assert percentile(list(range(1,101)),.95)==95
    assert percentile(list(range(1,11)),.95)==10
    assert percentile([],.95) is None

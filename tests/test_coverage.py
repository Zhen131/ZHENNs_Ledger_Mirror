from ledger_mirror.coverage import compute_coverage, coverage_report


def test_sample_coverage_counts(sample_trades):
    coverage = compute_coverage(sample_trades)
    assert coverage.trades == 51
    assert coverage.with_raw_text == 39
    assert coverage.with_note == 4
    assert coverage.with_either == 43
    assert round(coverage.raw_text_share, 2) == 0.76
    assert coverage.by_month["trades"].sum() == 51


def test_report_never_prints_note_text(sample_trades):
    report = coverage_report(compute_coverage(sample_trades))
    assert "Trades: 51" in report
    for trade in sample_trades.itertuples():
        if isinstance(trade.raw_text, str) and trade.raw_text:
            assert trade.raw_text not in report

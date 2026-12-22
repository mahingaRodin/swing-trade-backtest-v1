import pytest
from scripts.forward_demo import summarize, FIELDS


def test_forward_separation():
    def event(kind,key,gross):
        return dict(zip(FIELDS, ['2026-12-22T01:00:00+00:00','demo',kind,key,gross,1,-1,10]))
    signal = event('signal','a',0)
    rows = [signal,event('closed','x',12),event('closed','y',-10)]
    result, = summarize(rows)
    assert (result['net'],result['win_pct'],result['signals']) == (-2,50,1)
    assert result['over_budget'] == 1 and result['closed_drawdown'] == 12
    assert list(summarize([signal]))[0]['win_pct'] is None
    with pytest.raises(ValueError):
        list(summarize(rows+[signal]))

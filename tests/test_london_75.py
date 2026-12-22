import numpy as np
import pytest
from scripts.london_75 import session, account


def quotes():
    h = 3600000
    return np.array([[0,125000,125002],[h-500,125100,125102],
                     [h,125101,125103],[h+250,125105,125107],
                     [h+500,124970,124972],[8*h,125009,125011]])


def test_next_quote_and_gap():
    trade = session(quotes(), 0, 2)
    assert trade['entry'] == 1.25109
    assert trade['exit'] == 1.24968
    assert trade['reason'] == 'stop'
    assert trade['net'] < -trade['risk']
    assert account([trade],1000)[0]['trades'] == 0
    base, logs = account([trade],1)
    assert logs[0]['units'] * trade['risk'] <= .1875
    assert base['exceeded'] == 1
    assert base['end'] == pytest.approx(75 + trade['net']*logs[0]['units'])
    assert account([trade],1,buffer_pips=2)[1][0]['units'] < logs[0]['units']


def test_short_uses_ask_to_exit():
    x = quotes()
    x[2:5,1:] = [[124999,125001],[124995,124997],[124970,125101]]
    t = session(x,0,2)
    assert t['side'] == -1 and t['reason'] == 'stop'
    assert t['exit'] == 1.25103


def test_spread_rejection():
    x = quotes()
    x[3,2] += 10
    assert session(x,0,2) == 'quote_rejection'

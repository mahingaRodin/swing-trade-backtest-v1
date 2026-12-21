import json
from pathlib import Path

PRESETS = Path(__file__).resolve().parents[1] / "ctrader" / "presets"


def read_preset(name):
    preset = json.loads((PRESETS / (name + ".cbotset")).read_text())
    assert preset["Chart"] == {"Symbol": "GBPUSD", "Period": "h4"}
    return preset["Parameters"]


def test_comparison_changes_only_entry_model():
    original = read_preset("swing_retest")
    structure = read_preset("swing_retest_structure")
    assert original["EntryModel"] == "swing_retest"
    assert structure == dict(original, EntryModel="swing_retest_structure")
    assert original["EnableDemoExecution"] == "false"
    assert original["AllowOrderSubmission"] == "true"
    assert original["RiskPercent"] == "1.0"
    assert original["MaximumDailyLossPercent"] == "2.0"
    assert original["LogTradeExcursions"] == "true"
    assert original["AllowShorts"] == "false"


def test_demo_and_signal_presets():
    original = read_preset("swing_retest")
    assert read_preset("signals_only") == dict(original, AllowOrderSubmission="false")
    assert read_preset("demo") == dict(
        original, EnableDemoExecution="true", RiskPercent="0.25",
        MaximumDailyLossPercent="1.0"
    )
    assert original["MaximumPositions"] == "1"
    assert original["BlockAfterDailyLoss"] == "true"
    assert original["MaximumSpreadPips"] == "1.0"

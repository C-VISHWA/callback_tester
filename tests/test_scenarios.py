import pytest
from simulator.scenarios import all_scenarios
from simulator.runner import run

@pytest.mark.parametrize("s", all_scenarios(), ids=lambda s: s.name)
def test_scenario(s):
    r = run(s)
    assert r["passed"], r["checks"]

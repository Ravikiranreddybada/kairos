import logging
from typing import cast

from kairos.agent.tools import ToolContext, execute
from kairos.data.warehouse import Warehouse
from kairos.observability import TOOL_CALLS, trace


def test_internal_error_logged_and_sanitised(caplog, monkeypatch):
    wh = Warehouse()
    def fail(*args, **kwargs):
        raise RuntimeError('private detail')
    monkeypatch.setattr(wh, 'query', fail)
    ctx = ToolContext(wh, cast(object, None), cast(object, None))
    metric = TOOL_CALLS.labels('run_sql', 'internal_error')
    before = metric._value.get()
    with caplog.at_level(logging.ERROR), trace('trace-test'):
        outcome = execute(ctx, 'run_sql', {'query': 'SELECT 1'})
    assert outcome.output == {'error': 'internal tool error: RuntimeError'}
    assert outcome.is_error
    assert metric._value.get() == before + 1
    record = next(r for r in caplog.records if r.levelno == logging.ERROR)
    assert record.exc_info and record.exc_info[0] is RuntimeError
    assert record.fields['tool'] == 'run_sql'
    assert record.fields['trace_id'] == 'trace-test'
    wh.close()

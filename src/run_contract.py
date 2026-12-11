"""Read the step contract persisted by each M5 or M6 runner."""
import json

M5_STEPS = ('src/ingest.py', 'src/load.py', 'src/clean.py', 'src/validate.py')
STEPS = (*M5_STEPS[:-1], 'src/build_serving.py', M5_STEPS[-1])


def completed_steps(rows, *, rebuild=False):
    """Rows contain (step, exit_code, detail). Older fixture logs omit the contract."""
    observed = []
    declared = []
    for step, code, detail in rows:
        if code:
            return False
        contract = json.loads(detail).get('expected_steps', M5_STEPS[1:] if rebuild else M5_STEPS)
        observed.append(step)
        declared.append(tuple(contract))
    allowed = (M5_STEPS[1:], STEPS[1:]) if rebuild else (M5_STEPS, STEPS)
    return bool(declared) and declared[0] in allowed and all(c == declared[0] for c in declared) and sorted(observed) == sorted(declared[0])

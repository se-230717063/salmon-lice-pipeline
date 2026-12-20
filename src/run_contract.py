"""Read the online or offline step contract persisted by each M5–M7 runner."""
import json

M5_STEPS = ('src/ingest.py', 'src/load.py', 'src/clean.py', 'src/validate.py')
M6_STEPS = (*M5_STEPS[:-1], 'src/build_serving.py', M5_STEPS[-1])
STEPS = (*M6_STEPS[:-1], 'src/build_training.py', 'src/validate.py', 'src/train_model.py')
ONLINE = (M5_STEPS, M6_STEPS, STEPS)
OFFLINE = tuple(steps[1:] for steps in ONLINE)


def completed_steps(rows, *, rebuild=False):
    """Rows contain (step, exit_code, detail). Older fixture logs omit the contract."""
    observed = []
    declared = []
    for step, code, detail in rows:
        if code:
            return False
        try:
            data = json.loads(detail)
        except (ValueError, TypeError):
            return False
        if not isinstance(data, dict):
            return False
        contract = data.get('expected_steps', M5_STEPS[1:] if rebuild else M5_STEPS)
        if not isinstance(contract, (list, tuple)):
            return False
        observed.append(step)
        declared.append(tuple(contract))
    allowed = OFFLINE if rebuild else ONLINE
    return (bool(declared) and declared[0] in allowed
            and all(c == declared[0] for c in declared) and tuple(observed) == declared[0])

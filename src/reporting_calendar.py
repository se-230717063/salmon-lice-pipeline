from datetime import timedelta


def latest_due_monday(clock):
    """Previous ISO week after its Tuesday deadline, on the pipeline's UTC clock."""
    day = clock.date()
    lag = 14 if day.weekday() < 2 else 7
    return day - timedelta(days=day.weekday() + lag)

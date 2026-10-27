"""Energy label check. Design fixture. Does not measure joules."""

LABELS = {"MEASURED", "ESTIMATED", "UNAVAILABLE"}
NOT_JOULES = {"tokens", "price", "elapsed_time", "cpu"}


def label_energy(sample):
    if not isinstance(sample, dict):
        return {"label": "UNAVAILABLE", "accepted": False, "reason": "not_a_sample"}
    label = sample.get("label")
    unit = sample.get("unit")
    if label not in LABELS:
        return {"label": "UNAVAILABLE", "accepted": False, "reason": "unlabeled"}
    if unit in NOT_JOULES:
        return {"label": label, "accepted": False, "reason": "not_joules"}
    if label == "UNAVAILABLE" or sample.get("value") is None:
        return {"label": "UNAVAILABLE", "accepted": True, "reason": "absence_is_not_zero"}
    return {"label": label, "accepted": True, "reason": "labeled"}

from typing import List, Dict, Any
import json
import os

# Load editable config from rules.json if present. The web UI will edit this file.
DEFAULT_RULES = {
    "labels": [
        {"id": "low", "name": "Low", "value": 20.0},
        {"id": "med", "name": "Med", "value": 50.0},
        {"id": "high", "name": "High", "value": 85.0}
    ],
    "weights": {
        "adj_high_to_high": 0.6,
        "both_weight": 1.0
    },
    "default_priority": 40.0
}

RULES_PATH = os.path.join(os.path.dirname(__file__), 'rules.json')

def _load_rules():
    if os.path.isfile(RULES_PATH):
        try:
            with open(RULES_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return DEFAULT_RULES
    return DEFAULT_RULES

CONFIG = _load_rules()

def set_rules(new_rules: Dict[str, Any]):
    global CONFIG
    CONFIG = new_rules
    try:
        with open(RULES_PATH, 'w', encoding='utf-8') as f:
            json.dump(new_rules, f, indent=2)
    except Exception:
        pass


def _tri(x, a, b, c):
    """Triangular membership function."""
    if x <= a or x >= c:
        return 0.0
    if a < x < b:
        return (x - a) / (b - a)
    return (c - x) / (c - b)


def _trap(x, a, b, c, d):
    if x <= a or x >= d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if a < x < b:
        return (x - a) / (b - a)
    return (d - x) / (d - c)


def _severity_memberships(s):
    # s: 0..10
    low = _tri(s, 0, 0, 5)
    med = _tri(s, 2, 5, 8)
    high = _tri(s, 5, 10, 10)
    return {'low': low, 'med': med, 'high': high}


def _pub_memberships(p):
    low = _tri(p, 0, 0, 5)
    med = _tri(p, 2, 5, 8)
    high = _tri(p, 5, 10, 10)
    return {'low': low, 'med': med, 'high': high}


def _sens_memberships(s):
    low = _tri(s, 0, 0, 5)
    med = _tri(s, 2, 5, 8)
    high = _tri(s, 5, 10, 10)
    return {'low': low, 'med': med, 'high': high}


def _adj_memberships(a):
    low = _tri(a, 0, 0, 4)
    med = _tri(a, 2, 5, 8)
    high = _tri(a, 5, 10, 10)
    return {'low': low, 'med': med, 'high': high}


def _age_memberships(age):
    # age 0..100
    young = _tri(age, 0, 0, 25)
    adult = _tri(age, 20, 40, 60)
    elderly = _tri(age, 55, 80, 100)
    return {'young': young, 'adult': adult, 'elderly': elderly}


def _defuzz_from_activations(acts: Dict[str, float]) -> float:
    """Simple weighted defuzzification: map linguistic outputs to numbers and take weighted mean.
    acts: {'low': val, 'med': val, 'high': val}
    returns priority 0..100
    """
    # mapping: the older rule keys ('low','med','high') may be referenced by rules.
    # We'll allow both styles: if 'labels' configured, use those for defuzz mapping by id.
    labels = CONFIG.get('labels')
    if labels:
        mapping = {lab.get('id'): float(lab.get('value', 50.0)) for lab in labels}
    else:
        mapping = CONFIG.get('output_mapping', {'low': 20.0, 'med': 50.0, 'high': 85.0})

    num = 0.0
    den = 0.0
    for k, v in acts.items():
        num += mapping.get(k, 50.0) * v
        den += v
    if den == 0:
        return float(CONFIG.get('default_priority', 40.0))
    return float(num / den)


def compute_priority(features: Dict[str, float]):
    # extract features
    sev = features.get('severity', 4.0)
    age = features.get('age', 40.0)
    pub = features.get('public_importance', 3.0)
    adj = features.get('adjournments', 0.0)
    sens = features.get('sensitivity', 3.0)

    sev_m = _severity_memberships(sev)
    pub_m = _pub_memberships(pub)
    sens_m = _sens_memberships(sens)
    adj_m = _adj_memberships(adj)
    age_m = _age_memberships(age)

    # rule activations for output categories
    out = {'low': 0.0, 'med': 0.0, 'high': 0.0}
    activations = []

    # Rules (simple, explainable):
    # 1) If severity is high -> priority high
    a = sev_m['high']
    out['high'] = max(out['high'], a)
    activations.append({'rule': 'severity_high -> high', 'activation': a})

    # 2) If public importance high -> priority high
    a = pub_m['high']
    out['high'] = max(out['high'], a)
    activations.append({'rule': 'public_high -> high', 'activation': a})

    # 3) If sensitivity high -> priority high
    a = sens_m['high']
    out['high'] = max(out['high'], a)
    activations.append({'rule': 'sensitivity_high -> high', 'activation': a})

    # 4) If adjournments high -> priority med/high
    a_med = adj_m['high']
    a_high = a_med * CONFIG.get('weights', {}).get('adj_high_to_high', 0.6)
    out['med'] = max(out['med'], a_med)
    out['high'] = max(out['high'], a_high)
    activations.append({'rule': 'adjournments_high -> med', 'activation': a_med})
    activations.append({'rule': 'adjournments_high -> high', 'activation': a_high})

    # 5) If age is young or elderly -> priority med
    a = age_m['young']
    out['med'] = max(out['med'], a)
    activations.append({'rule': 'age_young -> med', 'activation': a})
    a = age_m['elderly']
    out['med'] = max(out['med'], a)
    activations.append({'rule': 'age_elderly -> med', 'activation': a})

    # 6) Combined rules: severity high + public high
    both = min(sev_m['high'], pub_m['high'])
    both_w = both * CONFIG.get('weights', {}).get('both_weight', 1.0)
    out['high'] = max(out['high'], both_w)
    activations.append({'rule': 'severity_high AND public_high -> high', 'activation': both_w})

    # 7) If severity med and sensitivity med -> med
    a = min(sev_m['med'], sens_m['med'])
    out['med'] = max(out['med'], a)
    activations.append({'rule': 'severity_med AND sensitivity_med -> med', 'activation': a})

    # 8) Default low if nothing else
    out['low'] = max(out['low'], 1.0 - max(out['med'], out['high']))
    activations.append({'rule': 'default_low', 'activation': out['low']})

    score = _defuzz_from_activations(out)
    # scale to 0..100
    if score < 0:
        score = 0.0
    if score > 100:
        score = 100.0
    explanation = {
        'activations': activations,
        'out': out
    }
    return score, explanation


def prioritize_cases(cases: List[Dict]) -> List[Dict]:
    """Incoming cases: list of dict with keys 'filename', 'text', 'features'.
    Returns ranked list (descending priority) with added 'priority' key.
    """
    out = []
    for c in cases:
        features = c.get('features', {})
        pr, expl = compute_priority(features)
        item = c.copy()
        item['priority'] = round(pr, 2)
        item['explanation'] = expl
        out.append(item)

    # overall sort
    out.sort(key=lambda x: x['priority'], reverse=True)

    # Map numeric priorities into categorical labels using configured mapping midpoints
    mapping = CONFIG.get('output_mapping', {'low': 20.0, 'med': 50.0, 'high': 85.0})
    low_v = float(mapping.get('low', 20.0))
    med_v = float(mapping.get('med', 50.0))
    high_v = float(mapping.get('high', 85.0))
    t1 = (low_v + med_v) / 2.0
    t2 = (med_v + high_v) / 2.0

    # assign category label
    for item in out:
        p = item['priority']
        if p <= t1:
            label = 'Low'
        elif p <= t2:
            label = 'Med'
        else:
            label = 'High'
        item['category_label'] = label

    # within-category ordering and ordinal assignment
    groups = {'High': [], 'Med': [], 'Low': []}
    for item in out:
        groups[item['category_label']].append(item)

    for label in groups:
        groups[label].sort(key=lambda x: x['priority'], reverse=True)
        for i, it in enumerate(groups[label], start=1):
            it['category_position'] = i
            it['category_rank_str'] = f"{label} {i}"

    # flatten groups back into a single ranked list preserving overall ordering
    # (we already have overall order in `out`) so just return out
    return out



from fuzzy_engine import prioritize_cases


def test_prioritize_returns_list_and_explanation():
    cases = [
        {'filename': 'a.txt', 'text': 'Serious murder case', 'features': {'severity': 9.0, 'age': 30, 'public_importance': 8.0, 'adjournments': 1, 'sensitivity': 8.0}},
        {'filename': 'b.txt', 'text': 'Property dispute', 'features': {'severity': 4.0, 'age': 45, 'public_importance': 2.0, 'adjournments': 0, 'sensitivity': 2.0}},
    ]
    ranked = prioritize_cases(cases)
    assert isinstance(ranked, list)
    assert 'priority' in ranked[0]
    assert 'explanation' in ranked[0]
    assert 0 <= ranked[0]['priority'] <= 100

import os
from parser_module import parse_case_file


def test_parse_sample_txt():
    base = os.path.dirname(__file__)
    # the sample_cases folder is one level up
    project_root = os.path.dirname(base)
    sample = os.path.join(project_root, 'sample_cases', 'case_property.txt')
    text, features = parse_case_file(sample)
    assert isinstance(text, str)
    assert isinstance(features, dict)
    assert 'severity' in features
    assert 'age' in features
    assert 'public_importance' in features
    assert 'adjournments' in features
    assert 'sensitivity' in features

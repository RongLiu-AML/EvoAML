from examples.workflow_demo import generate_synthetic_data, main


def test_synthetic_data_is_deterministic():
    assert generate_synthetic_data(10) == generate_synthetic_data(10)


def test_end_to_end_workflow_is_deterministic(capsys):
    first = main()
    capsys.readouterr()
    second = main()
    capsys.readouterr()
    assert first == second
    assert "authorized human review required" in first
    assert "Recommended for filing" not in first
    assert "demonstration score" in first

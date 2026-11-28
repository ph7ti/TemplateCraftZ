from backend.examples import EXAMPLES, get_example, get_examples


def test_examples_are_not_empty():
    assert len(get_examples()) >= 5


def test_example_contains_required_entities():
    for example in get_examples():
        assert example["title"]
        assert isinstance(example["items"], list)
        assert isinstance(example["triggers"], list)
        assert isinstance(example["macros"], list)


def test_get_example_returns_copy():
    first = get_example("linux-cpu")
    assert first is not None
    first["items"].clear()
    second = get_example("linux-cpu")
    assert second is not None
    assert second["items"]

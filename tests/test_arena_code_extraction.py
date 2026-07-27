from experiments.arena_mini.methods import extract_code


def test_extract_code_drops_top_level_model_test_harness():
    text = """```python
def flatten(d):
    return d

assert flatten({'a': 1}) == {'a': t}
print('done')
```"""
    code = extract_code(text)
    assert "assert" not in code
    assert "print(" not in code
    namespace = {}
    exec(code, namespace)
    assert namespace["flatten"]({"a": 1}) == {"a": 1}


def test_extract_code_keeps_assertions_inside_function_body():
    code = extract_code("""```python
def positive(x):
    assert x > 0
    return x
```""")
    assert "assert x > 0" in code

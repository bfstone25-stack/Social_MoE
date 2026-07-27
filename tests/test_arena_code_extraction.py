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


def test_extract_code_accepts_unclosed_fence_after_prose_preamble():
    # Real generations can exhaust their token budget before writing the
    # closing fence.  The leading explanation must not be sent to Python.
    code = extract_code("""说明文字，不属于提交代码。
```python
def parse_duration(s):
    return 0
""")
    assert code.startswith("def parse_duration")
    namespace = {}
    exec(code, namespace)
    assert namespace["parse_duration"]("") == 0

import pathlib
p = pathlib.Path("tests/test_chart_dark.py")
src = p.read_text(encoding="utf-8")
old = '''    sidebar = " ".join(_rules_for(base, '[data-testid="stSidebar"]'))
    assert "overflow-x: auto" in sidebar or "overflow-x: scroll" in sidebar, \\
        "sidebar must scroll across if the window is narrower than the panel"'''
assert src.count(old) == 1, src.count(old)
new = '''    # the scroll rule may sit in a grouped rule; check the whole block
    assert '[data-testid="stSidebar"] { overflow-x: auto' in base or \\
        '[data-testid="stSidebar"] { overflow-x: scroll' in base, \\
        "sidebar must scroll across if the window is narrower than the panel"'''
src = src.replace(old, new)
p.write_text(src, encoding="utf-8")
print("ok")

from pathlib import Path
path = Path(\ intellirecruit/settings.py\)
text = path.read_text()
target = \ from pathlib import Path\
if target not in text:
    raise SystemExit(\ target missing\)
text = text.replace(target, target + \ \\nimport os\, 1)
path.write_text(text)

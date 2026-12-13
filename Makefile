.PHONY: check test js-check manifest-check

check: test js-check manifest-check

test:
	python3 -m unittest discover -s tests -p "test_*.py" -v

js-check:
	node --check custom_components/aula_smart/frontend/aula-smart-card.js
	cmp -s dist/aula-smart-card.js custom_components/aula_smart/frontend/aula-smart-card.js
	python3 -c 'import json, pathlib, re; m=json.loads(pathlib.Path("custom_components/aula_smart/manifest.json").read_text("utf-8"))["version"]; c=re.search(r"^VERSION\s*=\s*\"([^\"]+)\"", pathlib.Path("custom_components/aula_smart/const.py").read_text("utf-8"), re.M).group(1); j=re.search(r"^const CARD_VERSION\s*=\s*\"([^\"]+)\"", pathlib.Path("custom_components/aula_smart/frontend/aula-smart-card.js").read_text("utf-8"), re.M).group(1); assert m == c == j, f"Version mismatch: manifest={m}, const={c}, card={j}"'
	node tests/test_card_render.mjs

manifest-check:
	python3 -c 'import json; m=json.load(open("custom_components/aula_smart/manifest.json")); k=list(m); assert k[:2]==["domain","name"] and k[2:]==sorted(k[2:]), k; h=json.load(open("hacs.json")); assert h.get("zip_release") and h.get("country")=="DK" and "render_readme" not in h'

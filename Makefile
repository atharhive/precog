.PHONY: test score demo film clean

test:
	python3 -m unittest discover -s tests -v

score:
	python3 bench/evaluate.py --agent agent_entry.py --log submission/outputs-dev.jsonl

demo:
	python3 service/app.py

film:
	cd film && ./build.sh

clean:
	python3 -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"
	python3 -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('film/frames','film/clips')]"

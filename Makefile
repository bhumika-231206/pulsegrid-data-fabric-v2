.PHONY: run incremental report serve test reset docker

run:
	python3 -m pulsegrid run

incremental:
	python3 -m pulsegrid run --incremental

report:
	python3 -m pulsegrid report

serve:
	python3 -m pulsegrid serve

test:
	python3 -m unittest discover -s tests -v

reset:
	python3 -m pulsegrid reset

docker:
	docker compose up --build

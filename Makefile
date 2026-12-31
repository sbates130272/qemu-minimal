# Makefile for qemu-minimal
# Standard targets for linting, testing, and building.

.PHONY: test lint typecheck build clean

test:
	pytest tests/ -v --tb=short

lint:
	shellcheck libvirt/create-nvme scripts/check-vm-devices.sh

typecheck:
	pyright qemu/ --outputjson

build:
	python -m build

clean:
	rm -rf dist/ *.egg-info/ .pytest_cache/ .mypy_cache/

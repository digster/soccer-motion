# Keep the checkout tests independent of the Mac-only inference runtimes.
PYTHON := uv run --no-project --no-cache python -B
CLIPS := soccer-clips

.PHONY: test test-local
test:
	$(PYTHON) -m unittest discover -s $(CLIPS) -v
	$(PYTHON) $(CLIPS)/flowhmr/test_stepover.py -v

# The full suite also reads licensed-runtime outputs from the completed pilot.
test-local: test
	$(PYTHON) $(CLIPS)/gvhmr/test_results.py -v

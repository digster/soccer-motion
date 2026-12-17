# Keep the checkout tests independent of the Mac-only inference runtimes.
PYTHON := uv run --no-project --no-cache python -B
APP := tools/RGBMoCap
CLIPS := soccer-clips
RUNTIME := "$(APP)/.setup/bootstrap-git/uv" run --offline --no-config --python "$(APP)/runtime/bin/python3.10" \
	--cache-dir "$(APP)/.setup/uv-cache" python -B

.PHONY: test test-local test-batch test-refined
test:
	$(PYTHON) -m unittest discover -s $(CLIPS) -v
	$(PYTHON) $(CLIPS)/flowhmr/test_stepover.py -v

# The full suite also reads licensed-runtime outputs from the completed pilot.
test-local: test
	$(PYTHON) $(CLIPS)/gvhmr/test_results.py -v
	$(RUNTIME) $(CLIPS)/sam3d/test_sam3d.py -v

# Requires the additional local queue projects and reviewed exports.
test-batch: test-local
	$(RUNTIME) $(CLIPS)/flowhmr/test_review.py -v
	/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python-exit-code 1 \
		--python $(CLIPS)/check_batch_rigs.py

# Keep the original reviews independently verifiable, including their decision
# to withhold uncorrected motion for the six tracks below.
test-refined: test-batch
	$(RUNTIME) $(CLIPS)/flowhmr/test_placement.py -v
	$(RUNTIME) $(CLIPS)/flowhmr/test_refine.py -v
	/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python-exit-code 1 \
		--python $(CLIPS)/check_batch_rigs.py -- --refined

# SAM `BuildMethod: makefile`: builds the Lambda package without Docker by downloading manylinux arm64 wheels for
# Python 3.12 with pip (works from macOS or Linux). `sam build` calls `make build-ApiFunction` with ARTIFACTS_DIR set.
PY ?= python3
PLATFORM_FLAGS = --platform manylinux_2_28_aarch64 --platform manylinux_2_27_aarch64 --platform manylinux2014_aarch64 \
                 --platform manylinux_2_17_aarch64 --only-binary=:all: --python-version 3.12 --implementation cp

.PHONY: build-ApiFunction sync test size

build-ApiFunction:
	@test -f src/trust_rules.py -a -f src/artifacts/demo_seed.json || { echo "run ./sync_artifacts.sh first (generated copies missing)"; exit 1; }
	$(PY) -m pip install --quiet --upgrade --target "$(ARTIFACTS_DIR)" $(PLATFORM_FLAGS) -r requirements.txt
	cp src/*.py "$(ARTIFACTS_DIR)/"
	rm -rf "$(ARTIFACTS_DIR)/artifacts" && cp -R src/artifacts "$(ARTIFACTS_DIR)/artifacts"
	# trim what the runtime never imports (tests, caches, type stubs, pip metadata of pure deps)
	find "$(ARTIFACTS_DIR)" -type d \( -name tests -o -name test -o -name __pycache__ -o -name "*.dist-info" \) -prune -exec rm -rf {} +
	find "$(ARTIFACTS_DIR)" -type f \( -name "*.pyc" -o -name "*.pyi" \) -delete
	rm -rf "$(ARTIFACTS_DIR)/bin" "$(ARTIFACTS_DIR)/numpy/f2py" "$(ARTIFACTS_DIR)/onnxruntime/tools" \
	       "$(ARTIFACTS_DIR)/onnxruntime/datasets" "$(ARTIFACTS_DIR)/onnxruntime/quantization" "$(ARTIFACTS_DIR)/onnxruntime/transformers"
	du -sh "$(ARTIFACTS_DIR)"

sync:
	./sync_artifacts.sh

test:
	$(PY) -m pytest tests -q

size: # unzipped size of the last `sam build`
	du -sh .aws-sam/build/ApiFunction

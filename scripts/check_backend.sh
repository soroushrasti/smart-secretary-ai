#!/bin/sh
set -eu
python -m compileall -q app migrations scripts
python -m pytest -q
alembic history

#!/bin/sh
# Runs once before each deployment. If it fails, the deployment stops.
set -e
alembic upgrade head
python -m app.seed   # the list of features, without the made-up places

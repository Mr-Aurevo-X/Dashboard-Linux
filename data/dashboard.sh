#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
export PYTHONPATH=/app/lib
exec python3 -m dashboard "$@"

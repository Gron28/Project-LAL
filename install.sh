#!/bin/sh
# Installs LAL, with Air inside, on Linux: sh install.sh. It says what it makes and asks before it does.
exec sh "$(dirname -- "$0")/lal" install "$@"

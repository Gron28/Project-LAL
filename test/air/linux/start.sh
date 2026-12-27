#!/bin/sh
# Starts the desktop of the container and runs a command on it: start.sh COMMAND...
#   COMPOSITOR=none   leaves out the compositor, as on a plain or old desktop
#   MANAGER=xfwm4     another window manager instead of openbox
#   SIZE=1920x1080    another size of the screen
#   NUMBER=8          the number of the screen, to run several desktops side by side
export HOME="$(mktemp -d)"          # nothing is left over from the last time
export XDG_RUNTIME_DIR="$HOME/run"
mkdir -m 700 "$XDG_RUNTIME_DIR"
export DISPLAY=":${NUMBER:=7}" XDG_SESSION_TYPE=x11 XDG_CURRENT_DESKTOP=Openbox GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1
Xvfb "$DISPLAY" -screen 0 "${SIZE:-1280x800}x24" -nolisten tcp >"/tmp/xvfb$NUMBER.log" 2>&1 &
export SERVER=$!
for _ in $(seq 100); do [ -e "/tmp/.X11-unix/X$NUMBER" ] && break; sleep 0.05; done
dbus-run-session -- sh -c '
    ${MANAGER:=openbox} >"/tmp/manager$NUMBER.log" 2>&1 &
    [ "$COMPOSITOR" = none ] || [ "$MANAGER" = xfwm4 ] || picom --backend xrender --config /dev/null >/tmp/picom.log 2>&1 &
    /usr/libexec/at-spi-bus-launcher --launch-immediately >/dev/null 2>&1 &
    sleep 0.7
    "$@"' start "$@"
code=$?
kill "$SERVER"
exit "$code"

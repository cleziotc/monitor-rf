#!/bin/bash
set -eu
# Senha aleatória de sessão X. Somente o cliente HDMI tem cópia.
export XAUTHORITY=/run/monitor-rf-x/auth
install -d -m 0700 -o monitor-screen -g monitor-screen /run/monitor-rf-x/user
touch "$XAUTHORITY"
chmod 600 "$XAUTHORITY"
xauth -f "$XAUTHORITY" add :0 . "$(mcookie)"
chown root:monitor-screen "$XAUTHORITY"
chmod 640 "$XAUTHORITY"
exec /usr/bin/xinit /usr/bin/setpriv --reuid=monitor-screen --regid=monitor-screen --init-groups --no-new-privs \
 /usr/bin/env HOME=/run/monitor-rf-x/user XDG_RUNTIME_DIR=/run/monitor-rf-x/user WEBKIT_DISABLE_DMABUF_RENDERER=1 \
 /usr/bin/dbus-run-session -- /usr/bin/python3 -I /usr/local/lib/monitor-rf/screen.py \
 -- /usr/lib/xorg/Xorg :0 vt1 -keeptty -nolisten tcp -nocursor -s 0 -dpms -auth "$XAUTHORITY" -config /etc/X11/monitor-rf.conf

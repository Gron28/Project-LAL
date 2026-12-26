# A small Linux desktop without a monitor, to try the screen helper for real. test/air/linux/live_linux.py says how to use it.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
# What a desktop with X11 has: a server, a window manager, a compositor, the two buses, and what the helper needs.
RUN apt-get update && apt-get install -y --no-install-recommends \
        xvfb openbox picom dbus dbus-user-session at-spi2-core gsettings-desktop-schemas \
        python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 \
        fonts-dejavu-core fonts-noto-color-emoji adwaita-icon-theme shared-mime-info desktop-file-utils \
        x11-utils x11-xserver-utils xdotool xinput xterm procps \
    && rm -rf /var/lib/apt/lists/*
# Programs with other toolkits: GTK 4, GTK 3 and Qt.
RUN apt-get update && apt-get install -y --no-install-recommends gnome-calculator gnome-text-editor mousepad python3-pyqt5 \
    && rm -rf /var/lib/apt/lists/*
# Two paint programs, and what a drawing area of GTK 4 is made with.
RUN apt-get update && apt-get install -y --no-install-recommends drawing mtpaint gir1.2-gtk-4.0 dconf-gsettings-backend \
    && rm -rf /var/lib/apt/lists/*
# Another window manager: with this one programs draw their own frames with a shadow around them, as on most desktops.
RUN apt-get update && apt-get install -y --no-install-recommends xfwm4 xfconf && rm -rf /var/lib/apt/lists/*
# For live_talk.py: sound without a loudspeaker or a microphone, a voice, and what starts the entries of a desktop.
RUN apt-get update && apt-get install -y --no-install-recommends pulseaudio pulseaudio-utils espeak-ng libgtk-3-bin libglib2.0-bin \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home air
USER air
WORKDIR /home/air
ENV LANG=C.UTF-8 PYTHONPATH=/air/src PYTHONDONTWRITEBYTECODE=1

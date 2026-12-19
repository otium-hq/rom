# Headless Android emulator that boots a built system-image zip mounted at /image.zip.
# adb runs inside, so tests drive it with `docker exec`: no port mapping, no host adb.
FROM debian:trixie-slim
ARG CMDLINE_TOOLS=commandlinetools-linux-17093898_latest.zip
ENV ANDROID_HOME=/sdk
ENV PATH=/sdk/cmdline-tools/latest/bin:/sdk/emulator:/sdk/platform-tools:$PATH
# Reason: the emulator links X, GL and sound libs even with -no-window
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
      openjdk-21-jre-headless curl unzip ca-certificates \
      libgl1 libpulse0 libnss3 libxcomposite1 libxcursor1 libxi6 libxtst6 libasound2t64 \
      libxkbfile1 libxdamage1 libxrandr2 libxkbcommon0 libdbus-1-3 libbsd0 \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSLo /tmp/tools.zip "https://dl.google.com/android/repository/$CMDLINE_TOOLS" \
    && mkdir -p /sdk/cmdline-tools && unzip -q /tmp/tools.zip -d /sdk/cmdline-tools \
    && mv /sdk/cmdline-tools/cmdline-tools /sdk/cmdline-tools/latest && rm /tmp/tools.zip \
    && yes | sdkmanager --licenses >/dev/null && sdkmanager --install emulator platform-tools >/dev/null
COPY boot.sh /boot.sh
ENTRYPOINT ["/boot.sh"]

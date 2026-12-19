# Builds the e2e device APKs into /out in a pinned JDK 21 + Android SDK image; the suite copies them from there.
FROM eclipse-temurin:21-jdk-noble@sha256:43151467884a80872f6b3683c08969a8d07188ce3d0c357da52bb7e931c350c1

ENV ANDROID_HOME=/opt/android-sdk
RUN apt-get update \
	&& apt-get install -y --no-install-recommends unzip \
	&& rm -rf /var/lib/apt/lists/* \
	&& curl -fsSL -o /tmp/tools.zip https://dl.google.com/android/repository/commandlinetools-linux-17093898_latest.zip \
	&& mkdir -p $ANDROID_HOME/cmdline-tools \
	&& unzip -q /tmp/tools.zip -d $ANDROID_HOME/cmdline-tools \
	&& mv $ANDROID_HOME/cmdline-tools/cmdline-tools $ANDROID_HOME/cmdline-tools/latest \
	&& rm /tmp/tools.zip \
	&& yes | $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --licenses > /dev/null \
	&& $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager "platforms;android-36" "build-tools;36.0.0" "platform-tools" > /dev/null \
	&& chmod -R a+rwX $ANDROID_HOME

# Reason: a cached layer keeps the debug key stable across source changes, so rebuilt APKs install over old ones
RUN mkdir -p /root/.android && keytool -genkeypair -keystore /root/.android/debug.keystore -storepass android \
	-alias androiddebugkey -keypass android -keyalg RSA -validity 3650 -dname "CN=Android Debug,O=Android,C=US" > /dev/null 2>&1

COPY . /src
WORKDIR /src
RUN ./gradlew -q --console=plain assembleDebug assembleDebugAndroidTest \
	&& mkdir /out \
	&& cp app/build/outputs/apk/debug/app-debug.apk /out/e2e.apk \
	&& cp app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk /out/e2e-test.apk

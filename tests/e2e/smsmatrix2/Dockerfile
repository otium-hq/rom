# smsmatrix2 for the x86_64 emulator: the release F-Droid ships (fdroiddata su.mya.sms_matrix 0.3.0, same
# commit), built the same way, with only abiFilters changed (upstream pins arm64-v8a). Signed with a
# throwaway key; phones keep f-droid.org's build. The APK lands in /out.
FROM eclipse-temurin:21-jdk-noble@sha256:43151467884a80872f6b3683c08969a8d07188ce3d0c357da52bb7e931c350c1

ARG REPO=https://github.com/ma5ter/smsmatrix2
ARG COMMIT=0c078e39d61ab38e1396339e86ee931b74b12fd1
ENV ANDROID_HOME=/opt/android-sdk
RUN apt-get update \
	&& apt-get install -y --no-install-recommends unzip git \
	&& rm -rf /var/lib/apt/lists/* \
	&& curl -fsSL -o /tmp/tools.zip https://dl.google.com/android/repository/commandlinetools-linux-17093898_latest.zip \
	&& mkdir -p $ANDROID_HOME/cmdline-tools \
	&& unzip -q /tmp/tools.zip -d $ANDROID_HOME/cmdline-tools \
	&& mv $ANDROID_HOME/cmdline-tools/cmdline-tools $ANDROID_HOME/cmdline-tools/latest \
	&& rm /tmp/tools.zip \
	&& yes | $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --licenses > /dev/null \
	&& $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager "platforms;android-37" "build-tools;37.0.0" "platform-tools" > /dev/null

RUN git clone -q "$REPO" /src && git -C /src checkout -q "$COMMIT"
WORKDIR /src
RUN sed -i 's/listOf("arm64-v8a")/listOf("x86_64")/' app/build.gradle.kts \
	&& grep -q 'listOf("x86_64")' app/build.gradle.kts \
	&& ./gradlew -q --console=plain :app:assembleRelease \
	&& keytool -genkeypair -keystore /tmp/e2e.jks -storepass e2e-e2e -alias e2e -keyalg RSA -validity 2 \
		-dname CN=otium-e2e > /dev/null 2>&1 \
	&& mkdir /out \
	&& $ANDROID_HOME/build-tools/37.0.0/apksigner sign --ks /tmp/e2e.jks --ks-pass pass:e2e-e2e \
		--out /out/smsmatrix2.apk app/build/outputs/apk/release/app-release-unsigned.apk

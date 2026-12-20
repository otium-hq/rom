# Push e2e

Real apps on the emulator, pushed to through throwaway servers: ntfy (UnifiedPush), Synapse (Matrix),
GreenMail (IMAP) and Home Assistant. Each case runs `e2e.deliveries` times, the first in deep Doze,
each within `e2e.delivery_timeout_s`.

- `test_push.py`: UnifiedPush's example app through ntfy.
- `test_matrix.py`: Element X on Synapse, pushed through ntfy's Matrix gateway.
- `test_mail.py`: K-9 Mail over its IMAP IDLE connection to GreenMail.
- `test_homeassistant.py`: the Home Assistant companion app over its own websocket.

## Layout

The servers join the emulator container's network namespace and serve 10.0.2.2 (the address the
emulator gives its own container); the TLS ones use a throwaway CA from `services/certs.sh`.
The device helper (`device/`, a device-owner app) installs that CA as a user CA, which ntfy and
Element X trust. Pinned APKs are cached in `e2e.apk_cache` and checked against their sha256.

## Not in this gate

smsmatrix2 is tested on the real phone against the real homeserver, because the emulator can't host it:

- The emulator has no modem, and every effect it has except the "System" room echo sends an SMS.
- It trusts only system CAs, and Lineage gives no root to add the throwaway CA as one.
- Its bot rooms are end-to-end encrypted, so the test side would need an E2EE Matrix client.

On the phone, `SmsMatrixEcho` drives the phone's own Element X: it sends `e2e-test <uuid>` in the
bot's System room and waits up to 30 s for `Echo: e2e-test <uuid>`. Install the device helper
(build `device/`), then:

    adb shell am instrument -w -e class run.otium.e2e.SmsMatrixEcho -e room "'<bot> System'" \
        run.otium.e2e.test/androidx.test.runner.AndroidJUnitRunner

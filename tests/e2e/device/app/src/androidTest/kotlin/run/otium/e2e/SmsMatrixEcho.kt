package run.otium.e2e

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.Until
import java.util.UUID
import org.junit.Assert.assertNotNull
import org.junit.Test
import org.junit.runner.RunWith

/** smsmatrix2's round trip on a real phone, through the phone's own Element X (see tests/e2e/README.md).
 *
 * Run with `am instrument -w -e class run.otium.e2e.SmsMatrixEcho -e room "<bot> System" ...`.
 */
@RunWith(AndroidJUnit4::class)
class SmsMatrixEcho {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext

    /** A line sent in the bot's System room comes back as `Echo: <line>`. */
    @Test
    fun echoesTheSystemRoom() {
        // arrange
        val room = InstrumentationRegistry.getArguments().getString("room")!!
        val line = "e2e-test ${UUID.randomUUID()}"
        val device = launch(context, ELEMENT_X)
        tap(device, By.text(room))
        // act
        type(device, By.clazz("android.widget.EditText"), line)
        tap(device, By.desc("Send message"))
        // assert
        assertNotNull(
            "no echo of \"$line\"; on screen:\n${screen(device)}",
            device.wait(Until.findObject(By.text("Echo: $line")), UI_TIMEOUT_MS),
        )
    }
}

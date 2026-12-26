package run.otium.e2e

import android.content.Context
import android.content.Intent
import android.graphics.Rect
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.BySelector
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.StaleObjectException
import androidx.test.uiautomator.UiObject2
import androidx.test.uiautomator.Until
import java.io.ByteArrayOutputStream

const val UI_TIMEOUT_MS = 30_000L
private const val MAX_SWIPES = 5
private const val TAP_SHOWS_MS = 3_000L
private const val SWIPE_STEPS = 20

/** Starts `packageName` fresh and returns the device to drive it with. */
fun launch(context: Context, packageName: String): UiDevice {
    val launch = context.packageManager.getLaunchIntentForPackage(packageName)!!
    context.startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
    return UiDevice.getInstance(InstrumentationRegistry.getInstrumentation())
}

/** Types into a field through the keyboard, as a person would.
 *
 * Reason: with accessibility setText, Element X signs in (Synapse logs its sync and key uploads) but
 * its own login screen keeps spinning for minutes, with no System UI ANR; a relaunch shows the next
 * screen. Typed text moves on at once. No Back afterwards: the emulator's hardware keyboard means no
 * soft keyboard shows, so Back would race the field's focus and sometimes leave the screen.
 */
fun type(device: UiDevice, selector: BySelector, text: String) {
    onFresh(device, selector) { it.clear(); it.click() }
    // Reason: `input text` goes to whatever has focus; sent before the click lands, it's lost. Compose
    // puts the focus on a node inside the one a test tag matches, so either counts
    val focused = device.wait({ device.findObject(selector)?.let { it.isFocused || it.hasObject(By.focused(true)) } == true }, UI_TIMEOUT_MS)
    if (focused != true) throw AssertionError("$selector never took focus; on screen:\n${screen(device)}")
    // Reason: `input text` ends its argument at a space; %s is its escape for one
    device.executeShellCommand("input text ${text.replace(" ", "%s")}")
}

/** Clicks `selector` once it shows, failing with what's on screen instead.
 *
 * Reason: Compose screens replace their nodes while they settle, so a node found a moment ago can be
 * stale by the click; a stale one is looked up again, never clicked twice.
 */
fun tap(device: UiDevice, selector: BySelector) = onFresh(device, selector) { it.click() }

/** Runs `action` on `selector`'s node once it shows, looking the node up again if it went stale first. */
private fun onFresh(device: UiDevice, selector: BySelector, action: (UiObject2) -> Unit) {
    val done = device.wait({ device.findObject(selector)?.let { fresh(it, action) } == true }, UI_TIMEOUT_MS)
    if (done != true) throw AssertionError("couldn't act on $selector; on screen:\n${screen(device)}")
}

private fun fresh(node: UiObject2, action: (UiObject2) -> Unit): Boolean = try {
    action(node)
    true
} catch (_: StaleObjectException) {
    false
}

/** Clicks `selector` until `result` shows. Only for taps that do no harm twice, like picking an option.
 *
 * Reason: a tap on a screen that's still settling can get lost without an error.
 */
fun tapUntil(device: UiDevice, selector: BySelector, result: BySelector) {
    val done = device.wait({
        device.hasObject(result) || run {
            device.findObject(selector)?.let { node -> fresh(node) { it.click() } }
            device.wait(Until.hasObject(result), TAP_SHOWS_MS)
        }
    }, UI_TIMEOUT_MS)
    if (done != true) throw AssertionError("$selector didn't bring $result; on screen:\n${screen(device)}")
}

/** Waits for `selector`, failing with what's on screen instead. */
fun find(device: UiDevice, selector: BySelector, timeoutMs: Long = UI_TIMEOUT_MS): UiObject2 =
    device.wait(Until.findObject(selector), timeoutMs)
        ?: throw AssertionError("no $selector; on screen:\n${screen(device)}")

/** Waits until any of the selectors shows, returning the one that did, or null on timeout. */
fun findAny(device: UiDevice, vararg selectors: BySelector): BySelector? {
    val deadline = System.currentTimeMillis() + UI_TIMEOUT_MS
    while (System.currentTimeMillis() < deadline) {
        selectors.firstOrNull { device.hasObject(it) }?.let { return it }
        Thread.sleep(100)
    }
    return null
}

/** Swipes the screen up until `selector` shows, at most MAX_SWIPES times.
 *
 * Reason: holds no view between swipes; Compose screens replace their scrollable node while they
 * settle, so UiObject2.scrollUntil on it throws StaleObjectException.
 */
fun scrollTo(device: UiDevice, selector: BySelector) {
    repeat(MAX_SWIPES) {
        if (device.hasObject(selector)) return settle(device, selector)
        val x = device.displayWidth / 2
        device.swipe(x, device.displayHeight * 3 / 4, x, device.displayHeight / 4, SWIPE_STEPS)
    }
    if (!device.hasObject(selector)) throw AssertionError("no $selector after scrolling; on screen:\n${screen(device)}")
    settle(device, selector)
}

/** Waits until `selector`'s node holds still between two polls.
 *
 * Reason: a swipe leaves a fling running, and a tap during a fling only stops it; the field it was
 * meant for never takes focus.
 */
private fun settle(device: UiDevice, selector: BySelector) {
    var last: Rect? = null
    val still = device.wait({
        val now = device.findObject(selector)?.let { node -> boundsOf(node) }
        (now != null && now == last).also { last = now }
    }, UI_TIMEOUT_MS)
    if (still != true) throw AssertionError("$selector never stopped moving; on screen:\n${screen(device)}")
}

private fun boundsOf(node: UiObject2): Rect? = try {
    node.visibleBounds
} catch (_: StaleObjectException) {
    null
}

/** The visible window hierarchy, so a failed step says what was in the way. */
fun screen(device: UiDevice): String =
    ByteArrayOutputStream().also { device.dumpWindowHierarchy(it) }.toString()

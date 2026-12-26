package run.otium.e2e

import android.Manifest.permission.POST_NOTIFICATIONS
import android.app.admin.DevicePolicyManager
import android.app.admin.DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED
import android.content.ComponentName
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.util.Base64
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.StaleObjectException
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

private const val NTFY = "run.otium.ntfy"
private const val EXAMPLE = "org.unifiedpush.example"
const val ELEMENT_X = "io.element.android.x"
private const val K9 = "com.fsck.k9"
// Reason: Manifest has no constant for it below compileSdk 37
private const val ACCESS_LOCAL_NETWORK = "android.permission.ACCESS_LOCAL_NETWORK"
private const val HOME_ASSISTANT = "io.homeassistant.companion.android.minimal"
// Reason: onboarding has a handful of Next screens; more than that means one stopped advancing
private const val MAX_ONBOARDING_STEPS = 3
private const val MAIL_LOOKUP_MS = 180_000L

/** Device steps the host suite runs one at a time with `am instrument -e class PushSetup#<step>`. */
@RunWith(AndroidJUnit4::class)
class PushSetup {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val context = instrumentation.targetContext
    private val dpm = context.getSystemService(DevicePolicyManager::class.java)
    private val admin = ComponentName(context, Admin::class.java)

    /** Points ntfy at `serverUrl` through managed config, as setup does. */
    @Test
    fun configureNtfy() {
        // arrange
        val serverUrl = InstrumentationRegistry.getArguments().getString("serverUrl")
        // act
        dpm.setApplicationRestrictions(admin, NTFY, Bundle().apply { putString("default_base_url", serverUrl) })
        // assert
        assertEquals(serverUrl, dpm.getApplicationRestrictions(admin, NTFY).getString("default_base_url"))
    }

    /** Grants the comma-separated `packages` what setup grants on a real phone: notifications, and on
     * Android 17+ local network access to each that requests it.
     *
     * Reason: Android 17 drops a targetSdk-37 app's LAN connections (10.0.2.2 included) until it holds
     * ACCESS_LOCAL_NETWORK; the permission doesn't exist below SDK 37.
     */
    @Test
    fun grantPermissions() {
        // arrange
        val packages = InstrumentationRegistry.getArguments().getString("packages")!!.split(",")
        val wanted = packages.flatMap { pkg -> permissionsFor(pkg).map { pkg to it } }
        // act
        val refused = wanted.filterNot { (pkg, permission) ->
            dpm.setPermissionGrantState(admin, pkg, permission, PERMISSION_GRANT_STATE_GRANTED)
        }
        // assert
        assertTrue("not granted: $refused", refused.isEmpty())
    }

    private fun permissionsFor(packageName: String): List<String> {
        val requested = context.packageManager
            .getPackageInfo(packageName, PackageManager.GET_PERMISSIONS).requestedPermissions.orEmpty()
        val localNetwork = listOf(ACCESS_LOCAL_NETWORK).filter { Build.VERSION.SDK_INT >= 37 && it in requested }
        return listOf(POST_NOTIFICATIONS) + localNetwork
    }

    /** Trusts the suite's throwaway CA (base64 DER in `caCert`) as a user CA, as an MDM would. */
    @Test
    fun installCa() {
        // arrange
        val der = Base64.decode(InstrumentationRegistry.getArguments().getString("caCert"), Base64.DEFAULT)
        // act
        val installed = dpm.installCaCert(admin, der)
        // assert
        assertTrue(installed && dpm.hasCaCertInstalled(admin, der))
    }

    /** Taps the example app's Register; with ntfy the only distributor, it registers there directly. */
    @Test
    fun registerExample() {
        // arrange
        val device = launch(context, EXAMPLE)
        // act
        tap(device, By.text("Register"))
        // assert
        assertNotNull(
            "no endpoint shown; on screen:\n${screen(device)}",
            device.wait(Until.findObject(By.text("Endpoint")), UI_TIMEOUT_MS),
        )
    }

    /** Signs Element X in to `server` (host:port, https) as `user`, through its own login screens. */
    @Test
    fun loginElementX() {
        // arrange
        val args = InstrumentationRegistry.getArguments()
        val device = launch(context, ELEMENT_X)
        // act
        tap(device, By.text("Sign in manually"))
        type(device, By.res("change_server-server"), args.getString("server")!!)
        tap(device, By.res("login-continue"))
        type(device, By.res("login-email_username"), args.getString("user")!!)
        type(device, By.res("login-password"), args.getString("password")!!)
        tap(device, By.res("login-continue"))
        // Reason: once these credentials are in the session is stored; the 'Not now' sheet shows
        // on some flows only, so wait for the home screen or the sheet and dismiss it if it comes
        val chats = By.text("Chats")
        val notNow = By.text("Not now")
        if (findAny(device, chats, notNow) === notNow) {
            // Reason: the sheet can dismiss itself between the find and the tap; that is not a failure
            try {
                find(device, notNow).click()
            } catch (_: StaleObjectException) {
            }
        }
        // Reason: its login screen can stay blank after the session is stored; a relaunch shows the next one
        val signedIn = device.wait(Until.hasObject(chats), UI_TIMEOUT_MS) ||
            launch(context, ELEMENT_X).wait(Until.hasObject(chats), UI_TIMEOUT_MS)
        // assert
        assertTrue("not signed in; ${appState(device)}\non screen:\n${screen(device)}", signedIn)
    }

    /** The focused window and the app's pid, so a failure says whether the app is up at all. */
    private fun appState(device: UiDevice): String {
        fun line(command: String, needle: String) =
            device.executeShellCommand(command).lineSequence().firstOrNull { needle in it }?.trim()
        val focus = line("dumpsys window", "mCurrentFocus")
        val resumed = line("dumpsys activity activities", "topResumedActivity")
        val pid = device.executeShellCommand("pidof $ELEMENT_X").trim()
        return "focus: $focus; resumed: $resumed; pid: $pid"
    }

    /** Adds `email` to K-9 as a plain IMAP/SMTP account on `server` (ports 3143/3025), through its own screens. */
    @Test
    fun loginK9() {
        // arrange
        val args = InstrumentationRegistry.getArguments()
        val server = args.getString("server")!!
        val device = launch(context, K9)
        // act
        tap(device, By.res("onboarding_welcome_start_button"))
        tap(device, By.text("Add an email account"))
        type(device, By.res("account_setup_email_address_input"), args.getString("email")!!)
        tap(device, By.res("account_setup_next_button"))
        // Reason: K-9 looks the address up online first, which takes minutes on a bad line
        find(device, By.text("Configuration not found"), MAIL_LOOKUP_MS)
        tap(device, By.res("account_setup_next_button"))
        k9Server(device, server, "3143")
        scrollTo(device, field("Password"))
        type(device, field("Password"), args.getString("password")!!)
        tap(device, By.res("account_setup_next_button"))
        find(device, By.text("Outgoing server settings"))
        k9Server(device, server, "3025")
        tap(device, By.res("account_setup_next_button"))
        find(device, By.text("Archive folder"))
        tap(device, By.res("account_setup_next_button"))
        type(device, By.res("account_setup_display_options_display_name_input"), "e2e")
        tap(device, By.res("account_setup_next_button"))
        find(device, By.text("Check frequency"))
        tap(device, By.res("account_setup_next_button"))
        // assert
        assertNotNull("no inbox; on screen:\n${screen(device)}", device.wait(Until.findObject(By.res("com.fsck.k9:id/toolbarTitle").text("Inbox")), UI_TIMEOUT_MS))
    }

    /** Fills a K-9 server screen: `server`, no transport security, `port`. */
    private fun k9Server(device: UiDevice, server: String, port: String) {
        type(device, field("Server"), server)
        tap(device, field("Security"))
        tap(device, By.text("None"))
        // Reason: picking a security level resets the port to that level's default, so the port goes last
        type(device, field("Port"), port)
    }

    /** A K-9 text field, by the label it shows (required ones end in `*`). */
    private fun field(label: String) = By.clazz("android.widget.EditText").hasDescendant(By.textStartsWith(label))

    /** Signs Home Assistant in to `url` as `user`, naming this phone `device`, then reopens it.
     *
     * Reason: the app opens its notification websocket on launch, not when onboarding ends; without the
     * relaunch the first notifications wait for its 15-minute worker.
     */
    @Test
    fun loginHomeAssistant() {
        // arrange
        val args = InstrumentationRegistry.getArguments()
        val device = launch(context, HOME_ASSISTANT)
        // act
        // Reason: the app writes "Home\u00a0Assistant" with a no-break space, so exact text never matches
        tap(device, By.textStartsWith("Connect to my Home"))
        // Reason: the test server runs without zeroconf (services/homeassistant.yaml), so nothing is offered
        tap(device, By.text("Enter address manually"))
        type(device, By.clazz("android.widget.EditText"), args.getString("url")!!)
        tap(device, By.text("Connect"))
        type(device, By.res("username"), args.getString("user")!!)
        type(device, By.res("password"), args.getString("password")!!)
        tap(device, By.text("Log in"))
        find(device, By.text("How would you like to name this device?"))
        type(device, By.clazz("android.widget.EditText"), args.getString("device")!!)
        scrollTo(device, By.text("Save"))
        tap(device, By.text("Save"))
        // Reason: each screen's heading first, or the swipe lands on the outgoing screen
        find(device, By.textStartsWith("Local by default"))
        scrollTo(device, By.text("Got it"))
        tap(device, By.text("Got it"))
        find(device, By.textStartsWith("Let us help secure"))
        scrollTo(device, By.textStartsWith("Less secure"))
        // Reason: Next stays off until an option is picked
        tapUntil(device, By.textStartsWith("Less secure"), By.enabled(true).clickable(true).hasDescendant(By.text("Next")))
        // Reason: onboarding is a chain of re-composing screens before the notifications prompt;
        // advance one settled Next at a time, waiting for either the next screen or the prompt
        val allowed = By.text("Allow notifications")
        val next = By.text("Next")
        var steps = 0
        while (!device.hasObject(allowed) && steps < MAX_ONBOARDING_STEPS) {
            val shown = findAny(device, allowed, next)
            if (shown === allowed) break
            if (shown == null) throw AssertionError("no Next or $allowed; on screen:\n${screen(device)}")
            scrollTo(device, next)
            tap(device, next)
            // Reason: let the outgoing screen leave before looking again, or the next pass acts on it
            device.wait(Until.gone(next), UI_TIMEOUT_MS)
            steps++
        }
        find(device, allowed)
        tap(device, allowed)
        find(device, By.textStartsWith("Welcome"))
        launch(context, HOME_ASSISTANT)
        // assert
        assertNotNull("no dashboard; on screen:\n${screen(device)}", device.wait(Until.findObject(By.textStartsWith("Welcome")), UI_TIMEOUT_MS))
    }
}

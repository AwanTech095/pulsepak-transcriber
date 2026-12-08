package pk.pulsepak.mobile

import android.os.Bundle
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

private val Navy = Color(0xFF202D61)
private val Blue = Color(0xFF20619F)
private val Sky = Color(0xFF54BEF4)
private val TextDark = Color(0xFF11192D)
private val Muted = Color(0xFF65758D)
private val Outline = Color(0xFFC5CFDD)

private enum class Screen { SIGN_IN, LOADING, LINK, HOME, VISIT }

class MainActivity : ComponentActivity() {
    private val auth by lazy { PatientAuth() }
    private val api = PatientApi()

    private fun toast(message: String) =
        Toast.makeText(this, message, Toast.LENGTH_LONG).show()

    /** Reads this account's record; refreshes the ID token once if the server says it expired. */
    private suspend fun fetchRecord(): RecordResult {
        val token = auth.idToken() ?: return RecordResult.Failed("Sign in to continue.", true)
        val first = api.patientRecord(token)
        if (first !is RecordResult.Failed || !first.signInAgain) return first
        val fresh = auth.idToken(refresh = true) ?: return first
        return api.patientRecord(fresh)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = android.graphics.Color.rgb(37, 52, 105)
        window.navigationBarColor = android.graphics.Color.WHITE
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        setContent {
            MaterialTheme {
                val scope = rememberCoroutineScope()
                var screen by rememberSaveable { mutableStateOf(Screen.SIGN_IN) }
                var record by remember { mutableStateOf<PatientRecord?>(null) }
                var busy by remember { mutableStateOf(false) }
                var demoPrompt by remember { mutableStateOf(false) }

                fun signOut() {
                    auth.signOut()
                    record = null
                    screen = Screen.SIGN_IN
                }

                fun show(result: RecordResult) {
                    when (result) {
                        is RecordResult.Linked -> { record = result.patient; screen = Screen.HOME }
                        RecordResult.Unlinked -> { record = null; screen = Screen.LINK }
                        is RecordResult.Failed -> {
                            toast(result.message)
                            if (result.signInAgain) signOut()
                            else if (screen == Screen.LOADING) screen = Screen.SIGN_IN
                        }
                    }
                }

                fun loadRecord() {
                    screen = Screen.LOADING
                    scope.launch { show(fetchRecord()) }
                }

                // A returning user stays signed in with Firebase; reload their record.
                LaunchedEffect(Unit) {
                    if (auth.isSignedIn && (record == null || screen == Screen.SIGN_IN)) loadRecord()
                    else if (record == null && screen != Screen.SIGN_IN) screen = Screen.SIGN_IN
                }

                fun runAuth(action: suspend () -> Unit) {
                    if (busy) return
                    busy = true
                    scope.launch {
                        try {
                            action()
                            loadRecord()
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            toast(authMessage(e))
                        } finally {
                            busy = false
                        }
                    }
                }

                BackHandler(enabled = screen == Screen.HOME || screen == Screen.VISIT) {
                    if (screen == Screen.VISIT) screen = Screen.HOME else signOut()
                }
                val patient = record
                when {
                    screen == Screen.VISIT && patient != null ->
                        VisitDetails(patient = patient, onBack = { screen = Screen.HOME })
                    screen == Screen.HOME && patient != null ->
                        PatientHome(patient = patient, onBack = { signOut() },
                            onVisit = { screen = Screen.VISIT })
                    screen == Screen.LINK -> LinkScreen(
                        busy = busy,
                        onLink = { patientId, code ->
                            if (patientId.isBlank() || code.isBlank()) {
                                toast("Enter the patient ID and link code from your clinic.")
                            } else if (!busy) {
                                busy = true
                                scope.launch {
                                    try {
                                        val token = auth.idToken()
                                        if (token == null) show(RecordResult.Failed("Sign in to continue.", true))
                                        else show(api.link(token, patientId, code))
                                    } finally {
                                        busy = false
                                    }
                                }
                            }
                        },
                        onSignOut = { signOut() },
                    )
                    screen == Screen.LOADING -> LoadingScreen()
                    else -> SignInScreen(
                        busy = busy,
                        onSignIn = { email, password ->
                            if (email.isBlank() || password.isEmpty()) toast("Enter your email and password.")
                            else runAuth { auth.signIn(email, password) }
                        },
                        onSetUp = { email, password ->
                            if (email.isBlank() || password.isEmpty())
                                toast("Enter an email and a password, then tap Set up account.")
                            else runAuth { auth.createAccount(email, password) }
                        },
                        onForgot = { email ->
                            if (email.isBlank()) toast("Enter your email first.")
                            else scope.launch {
                                try {
                                    auth.sendPasswordReset(email)
                                    toast("If an account exists for this email, a reset link has been sent.")
                                } catch (e: CancellationException) {
                                    throw e
                                } catch (_: Exception) {
                                    toast("If an account exists for this email, a reset link has been sent.")
                                }
                            }
                        },
                        onPreview = { demoPrompt = true },
                        onUnavailable = { toast("Account feature is not connected yet") },
                    )
                }
                if (demoPrompt) {
                    AlertDialog(
                        onDismissRequest = { demoPrompt = false },
                        title = { Text("Open patient demo?") },
                        text = { Text("This preview uses fictional information. Email and password are not checked.") },
                        confirmButton = {
                            TextButton(onClick = {
                                demoPrompt = false
                                record = DemoPatientData.patient
                                screen = Screen.HOME
                            }) { Text("Open demo") }
                        },
                        dismissButton = {
                            TextButton(onClick = { demoPrompt = false }) { Text("Cancel") }
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun SignInScreen(
    busy: Boolean,
    onSignIn: (String, String) -> Unit,
    onSetUp: (String, String) -> Unit,
    onForgot: (String) -> Unit,
    onPreview: () -> Unit,
    onUnavailable: () -> Unit,
) {
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().background(Color.White)) {
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            BrandHeader(onUnavailable)
            Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
                Spacer(Modifier.height(32.dp))
                Text("Sign in", color = Navy, fontSize = 28.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(20.dp))
                FloatingField("Email", email, { email = it }, "name@example.com",
                    "email", KeyboardType.Email)
                Spacer(Modifier.height(13.dp))
                FloatingField("Password", password, { password = it }, "", "lock",
                    KeyboardType.Password, password = !showPassword,
                    trailing = {
                        Text(if (showPassword) "Hide" else "Show",
                            modifier = Modifier.clickable { showPassword = !showPassword }.padding(8.dp),
                            color = Muted, fontSize = 13.sp)
                    })
                Box(Modifier.fillMaxWidth()) {
                    TextButton(onClick = { onForgot(email) }, enabled = !busy,
                        modifier = Modifier.align(Alignment.CenterEnd)) {
                        Text("Forgot password?", color = Blue, fontWeight = FontWeight.SemiBold)
                    }
                }
                Spacer(Modifier.height(8.dp))
                Button(onClick = { onSignIn(email, password) }, enabled = !busy,
                    modifier = Modifier.fillMaxWidth().height(58.dp),
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(containerColor = Blue)) {
                    Text(if (busy) "Please wait..." else "Sign in", fontSize = 18.sp,
                        fontWeight = FontWeight.Bold)
                }
                TextButton(onClick = onPreview, modifier = Modifier.fillMaxWidth()) {
                    Text("Preview fictional patient demo", color = Blue)
                }
                Spacer(Modifier.height(22.dp))
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f).height(1.dp).background(Color(0xFFE0E7EE)))
                    Text("or", modifier = Modifier.padding(horizontal = 14.dp), color = Muted)
                    Box(Modifier.weight(1f).height(1.dp).background(Color(0xFFE0E7EE)))
                }
                Spacer(Modifier.height(18.dp))
                Row(modifier = Modifier.fillMaxWidth().height(58.dp)
                        .border(1.dp, Outline, RoundedCornerShape(50))
                        .clickable(onClick = onUnavailable),
                    horizontalArrangement = Arrangement.Center,
                    verticalAlignment = Alignment.CenterVertically) {
                    GoogleMark()
                    Spacer(Modifier.width(12.dp))
                    Text("Continue with Google", color = TextDark, fontSize = 18.sp,
                        fontWeight = FontWeight.SemiBold)
                }
            }
        }
        Column(Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 22.dp)) {
            Box(Modifier.fillMaxWidth().height(1.dp).background(Color(0xFFE0E7EE)))
            Box(Modifier.fillMaxWidth().height(58.dp)
                    .clickable(enabled = !busy) { onSetUp(email, password) },
                contentAlignment = Alignment.Center) {
                Text(buildAnnotatedString {
                    withStyle(SpanStyle(color = Color(0xFF49576D))) { append("First time? ") }
                    withStyle(SpanStyle(color = Blue, fontWeight = FontWeight.SemiBold)) {
                        append("Set up account")
                    }
                }, fontSize = 16.sp)
            }
        }
    }
}

@Composable
private fun LinkScreen(busy: Boolean, onLink: (String, String) -> Unit, onSignOut: () -> Unit) {
    var patientId by rememberSaveable { mutableStateOf("") }
    var code by rememberSaveable { mutableStateOf("") }

    Column(Modifier.fillMaxSize().background(Color.White)
            .verticalScroll(rememberScrollState()).navigationBarsPadding().imePadding()) {
        BrandHeader(onUnavailable = {})
        Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
            Spacer(Modifier.height(32.dp))
            Text("Link your record", color = Navy, fontSize = 28.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(6.dp))
            Text("Enter the patient ID and one-time link code given by your clinic.",
                color = Muted, fontSize = 15.sp, lineHeight = 21.sp)
            Spacer(Modifier.height(20.dp))
            FloatingField("Patient ID", patientId, { patientId = it.take(64) }, "", "id",
                KeyboardType.Text)
            Spacer(Modifier.height(13.dp))
            FloatingField("Link code", code, { code = it.take(32).uppercase() }, "",
                "lock", KeyboardType.Ascii)
            Spacer(Modifier.height(24.dp))
            Button(onClick = { onLink(patientId, code) }, enabled = !busy,
                modifier = Modifier.fillMaxWidth().height(58.dp),
                shape = RoundedCornerShape(50),
                colors = ButtonDefaults.buttonColors(containerColor = Blue)) {
                Text(if (busy) "Please wait..." else "Link record", fontSize = 18.sp,
                    fontWeight = FontWeight.Bold)
            }
            TextButton(onClick = onSignOut, enabled = !busy, modifier = Modifier.fillMaxWidth()) {
                Text("Sign out", color = Blue)
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun LoadingScreen() {
    Column(Modifier.fillMaxSize().background(Color.White)) {
        BrandHeader(onUnavailable = {})
        Box(Modifier.fillMaxWidth().padding(top = 48.dp), contentAlignment = Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator(color = Blue)
                Spacer(Modifier.height(14.dp))
                Text("Loading your record...", color = Muted, fontSize = 15.sp)
            }
        }
    }
}

@Composable
private fun FloatingField(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    icon: String,
    keyboardType: KeyboardType,
    password: Boolean = false,
    trailing: @Composable (() -> Unit)? = null,
) {
    var focused by remember { mutableStateOf(false) }
    val border = if (focused) Blue else Outline
    Box(Modifier.fillMaxWidth().height(72.dp)) {
        Row(
            Modifier.fillMaxWidth().padding(top = 7.dp).height(64.dp)
                .border(if (focused) 2.dp else 1.dp, border, RoundedCornerShape(5.dp))
                .padding(horizontal = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            FieldIcon(icon)
            Spacer(Modifier.width(14.dp))
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                modifier = Modifier.weight(1f).onFocusChanged { focused = it.isFocused },
                singleLine = true,
                textStyle = androidx.compose.ui.text.TextStyle(
                    color = TextDark, fontSize = 19.sp),
                keyboardOptions = KeyboardOptions(keyboardType = keyboardType),
                visualTransformation = if (password) PasswordVisualTransformation()
                    else VisualTransformation.None,
                cursorBrush = androidx.compose.ui.graphics.SolidColor(Blue),
                decorationBox = { inner ->
                    Box {
                        if (value.isEmpty() && placeholder.isNotEmpty()) {
                            Text(placeholder, color = TextDark, fontSize = 19.sp)
                        }
                        inner()
                    }
                },
            )
            trailing?.invoke()
        }
        Text(label,
            modifier = Modifier.padding(start = 12.dp).background(Color.White)
                .padding(horizontal = 4.dp),
            color = if (focused) Blue else Muted,
            fontSize = 14.sp,
        )
    }
}

@Composable
private fun BrandHeader(onUnavailable: () -> Unit) {
    Box(Modifier.fillMaxWidth().height(248.dp)) {
        Canvas(Modifier.fillMaxSize()) {
            val w = size.width
            val h = size.height
            drawRect(brush = Brush.linearGradient(listOf(Navy, Color(0xFF194C7C)),
                start = Offset.Zero, end = Offset(w, h)))
            fun wave(y: Float, color: Color, rise: Float) {
                val p = Path().apply {
                    moveTo(0f, y)
                    cubicTo(w * .23f, y + h * .22f, w * .62f, y - rise, w, y - h * .02f)
                    lineTo(w, h)
                    lineTo(0f, h)
                    close()
                }
                drawPath(p, color)
            }
            wave(h * .78f, Color(0xFF1E5B99), h * .10f)
            wave(h * .84f, Color(0xFF219CE2), h * .10f)
            wave(h * .91f, Color.White, h * .08f)
        }
        Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
            Spacer(Modifier.height(21.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Image(painterResource(R.drawable.mark_white), contentDescription = null,
                    modifier = Modifier.size(40.dp))
                Spacer(Modifier.width(9.dp))
                Text("PulsePak", color = Color.White, fontSize = 26.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.weight(1f))
                Box(Modifier.border(1.dp, Color(0xFF7DA4C7), RoundedCornerShape(50))
                        .clickable(onClick = onUnavailable)
                        .padding(horizontal = 14.dp, vertical = 7.dp)) {
                    Text("اردو", color = Color.White, fontSize = 17.sp)
                }
            }
            Spacer(Modifier.height(42.dp))
            Text("Connected care.", color = Color.White, fontSize = 29.sp,
                fontWeight = FontWeight.Bold, lineHeight = 32.sp)
            Text("Every visit.", color = Sky, fontSize = 29.sp,
                fontWeight = FontWeight.Bold, lineHeight = 32.sp)
        }
    }
}

@Composable
private fun FieldIcon(kind: String) {
    Canvas(Modifier.size(23.dp)) {
        val s = size.minDimension
        val stroke = 2.dp.toPx()
        if (kind == "email") {
            drawRoundRect(Muted, topLeft = Offset(s * .08f, s * .22f),
                size = Size(s * .84f, s * .56f),
                cornerRadius = androidx.compose.ui.geometry.CornerRadius(s * .06f),
                style = Stroke(stroke))
            drawLine(Muted, Offset(s * .09f, s * .26f), Offset(s * .5f, s * .53f),
                strokeWidth = stroke)
            drawLine(Muted, Offset(s * .91f, s * .26f), Offset(s * .5f, s * .53f),
                strokeWidth = stroke)
        } else if (kind == "phone") {
            drawRoundRect(Muted, topLeft = Offset(s * .25f, s * .08f),
                size = Size(s * .50f, s * .84f),
                cornerRadius = androidx.compose.ui.geometry.CornerRadius(s * .06f),
                style = Stroke(stroke))
            drawCircle(Muted, radius = s * .025f, center = Offset(s * .5f, s * .80f))
        } else {
            drawArc(Blue, startAngle = 180f, sweepAngle = 180f, useCenter = false,
                topLeft = Offset(s * .28f, s * .08f), size = Size(s * .44f, s * .54f),
                style = Stroke(stroke))
            drawRoundRect(Blue, topLeft = Offset(s * .18f, s * .43f),
                size = Size(s * .64f, s * .48f),
                cornerRadius = androidx.compose.ui.geometry.CornerRadius(s * .06f),
                style = Stroke(stroke))
        }
    }
}

@Composable
private fun GoogleMark() {
    Canvas(Modifier.size(21.dp)) {
        val line = 4.dp.toPx()
        val box = Size(size.width - line, size.height - line)
        val top = Offset(line / 2, line / 2)
        drawArc(Color(0xFF4285F4), -38f, 95f, false, top, box,
            style = Stroke(line, cap = StrokeCap.Round))
        drawArc(Color(0xFF34A853), 57f, 86f, false, top, box,
            style = Stroke(line, cap = StrokeCap.Round))
        drawArc(Color(0xFFFBBC05), 143f, 76f, false, top, box,
            style = Stroke(line, cap = StrokeCap.Round))
        drawArc(Color(0xFFEA4335), 219f, 105f, false, top, box,
            style = Stroke(line, cap = StrokeCap.Round))
        drawLine(Color(0xFF4285F4), Offset(size.width * .53f, size.height * .51f),
            Offset(size.width * .94f, size.height * .51f), strokeWidth = line,
            cap = StrokeCap.Round)
    }
}

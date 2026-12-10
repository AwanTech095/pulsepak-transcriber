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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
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
import kotlinx.coroutines.delay

private val Navy = Color(0xFF202D61)
private val Blue = Color(0xFF20619F)
private val Sky = Color(0xFF54BEF4)
private val TextDark = Color(0xFF11192D)
private val Muted = Color(0xFF65758D)
private val Outline = Color(0xFFC5CFDD)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val account = FirebaseAccount(this)
        // The debug demo intentionally starts at sign-in on each cold launch.
        // The patient-account link remains on the server; signing in restores it.
        if (BuildConfig.DEBUG && savedInstanceState == null) account.signOut()
        val patientApi = PatientApi(this)
        window.statusBarColor = android.graphics.Color.rgb(37, 52, 105)
        window.navigationBarColor = android.graphics.Color.WHITE
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        setContent {
            MaterialTheme {
                var splashVisible by remember { mutableStateOf(true) }
                LaunchedEffect(Unit) {
                    delay(2400)
                    splashVisible = false
                }
                var signedInEmail by remember { mutableStateOf(account.currentEmail) }
                var registerMode by rememberSaveable { mutableStateOf(false) }
                var authBusy by remember { mutableStateOf(false) }
                var authMessage by remember { mutableStateOf<String?>(null) }
                var home by rememberSaveable { mutableStateOf(false) }
                var visitDetails by rememberSaveable { mutableStateOf(false) }
                var demoPrompt by remember { mutableStateOf(false) }
                var patientResult by remember { mutableStateOf<PatientResult?>(null) }
                var patientBusy by remember { mutableStateOf(false) }
                var patientDetails by remember { mutableStateOf(false) }
                var showDemoConnection by remember { mutableStateOf(false) }
                var demoServerUrl by remember { mutableStateOf(patientApi.baseUrl.removePrefix("http://").substringBefore(':')) }
                var demoServerError by remember { mutableStateOf(false) }
                fun readPatient() {
                    patientBusy = true
                    account.getIdToken { token ->
                        if (token == null) runOnUiThread {
                            patientBusy = false
                            patientResult = PatientResult.Failure("Sign in again to verify your account.")
                        } else patientApi.read(token) { result -> runOnUiThread {
                            patientBusy = false
                            patientResult = result
                        } }
                    }
                }
                LaunchedEffect(signedInEmail) {
                    if (signedInEmail != null) readPatient()
                }
                BackHandler(enabled = home) {
                    if (visitDetails) visitDetails = false else home = false
                }
                if (splashVisible) {
                    PulsePakSplash()
                } else if (signedInEmail != null) {
                    val record = (patientResult as? PatientResult.Linked)?.record
                    if (record != null) {
                        if (patientDetails && record.latestVisit != null) VisitDetails(record,
                            onBack = { patientDetails = false })
                        else PatientHome(record,
                            onBack = {
                                account.signOut(); signedInEmail = null
                                patientResult = null; patientDetails = false
                            }, onVisit = { patientDetails = true })
                    } else PatientLinkScreen(
                        email = signedInEmail ?: "",
                        busy = patientBusy,
                        result = patientResult,
                        onRetry = { readPatient() },
                        onServerSettings = { showDemoConnection = true },
                        onLink = { id, code ->
                            patientBusy = true
                            account.getIdToken { token ->
                                if (token == null) runOnUiThread {
                                    patientBusy = false
                                    patientResult = PatientResult.Failure("Sign in again to verify your account.")
                                } else patientApi.link(token, id, code) { result -> runOnUiThread {
                                    patientBusy = false
                                    patientResult = result
                                } }
                            }
                        },
                        onSignOut = {
                            account.signOut(); signedInEmail = null; patientResult = null
                        },
                    )
                } else if (home) {
                    if (visitDetails) {
                        VisitDetails(patient = DemoPatientData.patient,
                            onBack = { visitDetails = false })
                    } else {
                        PatientHome(patient = DemoPatientData.patient,
                            onBack = { home = false },
                            onVisit = { visitDetails = true })
                    }
                } else {
                    SignInScreen(
                        registerMode = registerMode,
                        busy = authBusy,
                        message = authMessage,
                        onSubmit = { email, password ->
                            authBusy = true
                            authMessage = null
                            val done: (Boolean, String) -> Unit = { ok, message ->
                                runOnUiThread {
                                    authBusy = false
                                    authMessage = message
                                    if (ok) signedInEmail = account.currentEmail
                                }
                            }
                            if (registerMode) account.register(email, password, done)
                            else account.signIn(email, password, done)
                        },
                        onResetPassword = { email ->
                            account.resetPassword(email) { message ->
                                runOnUiThread { authMessage = message }
                            }
                        },
                        onToggleMode = {
                            registerMode = !registerMode
                            authMessage = null
                        },
                        onPreview = { demoPrompt = true },
                        onServerSettings = { showDemoConnection = true },
                        onUnavailable = {
                            Toast.makeText(this, "This option is not available yet",
                                Toast.LENGTH_SHORT).show()
                        },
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
                                home = true
                            }) { Text("Open demo") }
                        },
                        dismissButton = {
                            TextButton(onClick = { demoPrompt = false }) { Text("Cancel") }
                        },
                    )
                }
                if (showDemoConnection && BuildConfig.DEBUG) {
                    AlertDialog(
                        onDismissRequest = { showDemoConnection = false },
                        title = { Text("Demo connection") },
                        text = {
                            Column {
                                Text("Enter the laptop's Wi-Fi IP. Keep it connected to the phone hotspot.")
                                Spacer(Modifier.height(10.dp))
                                TextField(value = demoServerUrl, onValueChange = {
                                    demoServerUrl = it; demoServerError = false
                                }, label = { Text("Laptop IP address") },
                                    placeholder = { Text("10.192.190.108") },
                                    isError = demoServerError, singleLine = true)
                                if (demoServerError) Text("Enter the laptop's local IP, such as 10.192.190.108.",
                                    color = Color(0xFFAF3440))
                            }
                        },
                        confirmButton = {
                            TextButton(onClick = {
                                if (patientApi.setDemoBaseUrl(demoServerUrl)) {
                                    showDemoConnection = false
                                    if (signedInEmail != null) readPatient()
                                } else demoServerError = true
                            }) { Text("Save") }
                        },
                        dismissButton = {
                            TextButton(onClick = { showDemoConnection = false }) { Text("Cancel") }
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun PulsePakSplash() {
    Box(Modifier.fillMaxSize().background(
        Brush.verticalGradient(listOf(Navy, Color(0xFF194C7C), Blue))),
        contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Image(painterResource(R.drawable.mark_white), contentDescription = "PulsePak logo",
                modifier = Modifier.size(110.dp))
            Spacer(Modifier.height(19.dp))
            Text("PulsePak", color = Color.White, fontSize = 38.sp,
                fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(7.dp))
            Text("Connected care. Every visit.", color = Color(0xFFBDD8F0), fontSize = 16.sp)
            Spacer(Modifier.height(32.dp))
            CircularProgressIndicator(color = Sky, strokeWidth = 3.dp,
                modifier = Modifier.size(27.dp))
        }
    }
}

@Composable
private fun PatientLinkScreen(email: String, busy: Boolean, result: PatientResult?,
    onRetry: () -> Unit, onServerSettings: () -> Unit,
    onLink: (String, String) -> Unit, onSignOut: () -> Unit) {
    var patientId by rememberSaveable { mutableStateOf("") }
    var linkCode by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().background(Color.White).verticalScroll(rememberScrollState())
        .padding(24.dp), verticalArrangement = Arrangement.Center) {
        Text("Account connected", color = Navy, fontSize = 28.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(10.dp))
        Text(email, color = Muted)
        Spacer(Modifier.height(24.dp))
        when (result) {
            is PatientResult.Failure -> Text(result.message, color = Color(0xFFAF3440))
            PatientResult.Unlinked -> Text("No patient record is linked to this account yet.", color = TextDark)
            else -> Text("Checking your patient record...", color = Muted)
        }
        if (result == PatientResult.Unlinked || result is PatientResult.Failure && result.allowLink) {
            Spacer(Modifier.height(20.dp))
            Text("Link a patient record", color = Navy, fontSize = 20.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            Text("Enter the patient ID and one-time code supplied by the clinic.", color = Muted)
            Spacer(Modifier.height(14.dp))
            FloatingField("Patient ID", patientId, { patientId = it }, "Patient ID", "person", KeyboardType.Text)
            Spacer(Modifier.height(12.dp))
            FloatingField("Linking code", linkCode, { linkCode = it }, "One-time code", "lock", KeyboardType.Text)
            Spacer(Modifier.height(18.dp))
            Button(onClick = { onLink(patientId.trim(), linkCode.trim()) },
                enabled = !busy && patientId.isNotBlank() && linkCode.isNotBlank(),
                modifier = Modifier.fillMaxWidth(), colors = ButtonDefaults.buttonColors(containerColor = Blue)) {
                Text(if (busy) "Please wait..." else "Link record")
            }
        }
        TextButton(onClick = onRetry, enabled = !busy) { Text("Refresh record") }
        if (BuildConfig.DEBUG && result is PatientResult.Failure) {
            TextButton(onClick = onServerSettings) { Text("Demo connection") }
        }
        TextButton(onClick = onSignOut) { Text("Sign out") }
    }
}

@Composable
private fun SignInScreen(registerMode: Boolean, busy: Boolean, message: String?,
    onSubmit: (String, String) -> Unit, onResetPassword: (String) -> Unit,
    onToggleMode: () -> Unit, onPreview: () -> Unit,
    onServerSettings: () -> Unit, onUnavailable: () -> Unit) {
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().background(Color.White)) {
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            BrandHeader(onUnavailable)
            Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
                Spacer(Modifier.height(32.dp))
                Text(if (registerMode) "Set up account" else "Sign in", color = Navy,
                    fontSize = 28.sp, fontWeight = FontWeight.Bold)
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
                    TextButton(onClick = { onResetPassword(email) },
                        modifier = Modifier.align(Alignment.CenterEnd)) {
                        Text("Forgot password?", color = Blue, fontWeight = FontWeight.SemiBold)
                    }
                }
                Spacer(Modifier.height(8.dp))
                if (message != null) Text(message, color = Muted, fontSize = 13.sp)
                Button(onClick = { onSubmit(email.trim(), password) }, enabled = !busy,
                    modifier = Modifier.fillMaxWidth().height(58.dp),
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(containerColor = Blue)) {
                    Text(if (busy) "Please wait..." else if (registerMode) "Create account"
                        else "Sign in", fontSize = 18.sp, fontWeight = FontWeight.Bold)
                }
                TextButton(onClick = onPreview, modifier = Modifier.fillMaxWidth()) {
                    Text("Preview fictional patient demo", color = Blue)
                }
                if (BuildConfig.DEBUG) TextButton(onClick = onServerSettings,
                    modifier = Modifier.fillMaxWidth()) { Text("Demo connection", color = Muted) }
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
        Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
            Box(Modifier.fillMaxWidth().height(1.dp).background(Color(0xFFE0E7EE)))
            Box(Modifier.fillMaxWidth().height(58.dp).clickable(onClick = onToggleMode),
                contentAlignment = Alignment.Center) {
                Text(buildAnnotatedString {
                    withStyle(SpanStyle(color = Color(0xFF49576D))) {
                        append(if (registerMode) "Already registered? " else "First time? ")
                    }
                    withStyle(SpanStyle(color = Blue, fontWeight = FontWeight.SemiBold)) {
                        append(if (registerMode) "Sign in" else "Set up account")
                    }
                }, fontSize = 16.sp)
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

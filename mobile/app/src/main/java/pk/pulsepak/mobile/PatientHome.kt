package pk.pulsepak.mobile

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
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val HomeNavy = Color(0xFF202D61)
private val HomeBlue = Color(0xFF20619F)
private val HomeMuted = Color(0xFF64748B)
private val HomeBorder = Color(0xFFDCE5EF)
private val HomeBackground = Color(0xFFF5F8FC)

@Composable
fun PatientHome(patient: PatientRecord, onBack: () -> Unit, onVisit: () -> Unit,
                preview: Boolean = false) {
    Column(Modifier.fillMaxSize().background(HomeBackground)) {
        HomeHeader(patient, onBack)
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                .padding(horizontal = 22.dp),
        ) {
            Spacer(Modifier.height(20.dp))
            Text("Your care", color = HomeNavy, fontSize = 25.sp,
                fontWeight = FontWeight.Bold)
            Text("An overview of your health information",
                color = HomeMuted, fontSize = 14.sp)
            Spacer(Modifier.height(19.dp))
            HomeCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    AccentIcon("V")
                    Spacer(Modifier.width(13.dp))
                    Column {
                        Text("Latest visit", color = HomeNavy, fontSize = 17.sp,
                            fontWeight = FontWeight.Bold)
                        Text(patient.latestVisit?.date ?: "No visit available", color = HomeMuted, fontSize = 14.sp)
                    }
                }
                Spacer(Modifier.height(16.dp))
                if (patient.latestVisit != null) Box(
                    Modifier.fillMaxWidth().background(Color(0xFFEAF4FD),
                        RoundedCornerShape(12.dp)).clickable(onClick = onVisit).padding(14.dp)
                ) {
                    Text(if (preview) "Sample visit record" else "Visit record", color = HomeBlue, fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold)
                }
            }
            Spacer(Modifier.height(14.dp))
            HomeCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    AccentIcon("M")
                    Spacer(Modifier.width(13.dp))
                    Text("Medicines", color = HomeNavy, fontSize = 17.sp,
                        fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(13.dp))
                Text(if (patient.medicines.isEmpty())
                    "No medicine instructions are available."
                    else "${patient.medicines.size} medicine instructions available",
                    color = HomeMuted, fontSize = 14.sp, lineHeight = 21.sp)
            }
            Spacer(Modifier.height(14.dp))
            HomeCard {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    AccentIcon("F")
                    Spacer(Modifier.width(13.dp))
                    Text("Next follow-up", color = HomeNavy, fontSize = 17.sp,
                        fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(13.dp))
                Text(patient.nextFollowUp ?: "Not scheduled",
                    color = HomeMuted, fontSize = 14.sp)
            }
            Spacer(Modifier.height(22.dp))
            if (patient.demo) Text("This is a fictional patient record.",
                color = HomeMuted, fontSize = 12.sp)
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun HomeCard(content: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxWidth().border(1.dp, HomeBorder, RoundedCornerShape(17.dp))
            .background(Color.White, RoundedCornerShape(17.dp))
            .padding(18.dp),
        content = { content() },
    )
}

@Composable
private fun AccentIcon(letter: String) {
    Box(
        Modifier.size(42.dp).background(Color(0xFFE5F2FC), RoundedCornerShape(13.dp)),
        contentAlignment = Alignment.Center,
    ) {
        Text(letter, color = HomeBlue, fontSize = 18.sp, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun HomeHeader(patient: PatientRecord, onBack: () -> Unit) {
    Box(Modifier.fillMaxWidth().height(230.dp)) {
        Canvas(Modifier.fillMaxSize()) {
            val w = size.width
            val h = size.height
            drawRect(
                Brush.linearGradient(listOf(HomeNavy, Color(0xFF194C7C)),
                    Offset.Zero, Offset(w, h))
            )
            fun wave(y: Float, color: Color) {
                val path = Path().apply {
                    moveTo(0f, y)
                    cubicTo(w * .28f, y + h * .16f, w * .65f, y - h * .12f,
                        w, y - h * .03f)
                    lineTo(w, h)
                    lineTo(0f, h)
                    close()
                }
                drawPath(path, color)
            }
            wave(h * .80f, Color(0xFF1E5B99))
            wave(h * .86f, Color(0xFF219CE2))
            wave(h * .93f, HomeBackground)
        }
        Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
            Spacer(Modifier.height(18.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Image(painterResource(R.drawable.mark_white), contentDescription = null,
                    modifier = Modifier.size(37.dp))
                Spacer(Modifier.width(8.dp))
                Text("PulsePak", color = Color.White, fontSize = 23.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.weight(1f))
                Box(
                    Modifier.border(1.dp, Color(0xFF8DB3D4), RoundedCornerShape(40.dp))
                        .padding(horizontal = 11.dp, vertical = 5.dp),
                ) {
                    Text(if (patient.demo) "DEMO" else "PATIENT", color = Color.White, fontSize = 11.sp,
                        fontWeight = FontWeight.Bold)
                }
            }
            Spacer(Modifier.height(29.dp))
            Text("Hello, ${patient.name.substringBefore(' ')}", color = Color.White, fontSize = 28.sp,
                fontWeight = FontWeight.Bold)
            Text(patient.registration, color = Color(0xFFBDD8F0),
                fontSize = 14.sp)
            Spacer(Modifier.height(11.dp))
            Text("‹  Back to sign in",
                modifier = Modifier.clickable(onClick = onBack).padding(vertical = 4.dp),
                color = Color.White, fontSize = 13.sp)
        }
    }
}

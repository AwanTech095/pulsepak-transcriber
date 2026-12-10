package pk.pulsepak.mobile

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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

private val Navy = Color(0xFF202D61)
private val Blue = Color(0xFF20619F)
private val Muted = Color(0xFF64748B)
private val Background = Color(0xFFF5F8FC)
private val Border = Color(0xFFDCE5EF)

@Composable
fun VisitDetails(patient: PatientRecord, onBack: () -> Unit, preview: Boolean = false) {
    val visit = patient.latestVisit ?: return
    Column(Modifier.fillMaxSize().background(Background)) {
        VisitHeader(patient, onBack)
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                .padding(horizontal = 22.dp),
        ) {
            Spacer(Modifier.height(16.dp))
            if (preview) Box(
                Modifier.fillMaxWidth().background(Color(0xFFE5F2FC),
                    RoundedCornerShape(12.dp)).padding(14.dp),
            ) {
                Text("Fictional example from the project report",
                    color = Blue, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(16.dp))
            DetailCard {
                Text("Consultation", color = Navy, fontSize = 18.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(14.dp))
                DetailRow("Date", visit.date)
                Spacer(Modifier.height(10.dp))
                DetailRow("Clinician", visit.clinician)
                Spacer(Modifier.height(10.dp))
                DetailRow("Patient", patient.name)
            }
            Spacer(Modifier.height(14.dp))
            DetailCard {
                Text("Visit summary", color = Navy, fontSize = 18.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(12.dp))
                Text(visit.summary, color = Color(0xFF25334D), fontSize = 15.sp,
                    lineHeight = 23.sp)
            }
            Spacer(Modifier.height(14.dp))
            DetailCard {
                Text("Recorded observations", color = Navy, fontSize = 18.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(14.dp))
                if (visit.observations.isEmpty()) Text("No observations available", color = Muted)
                visit.observations.forEach { observation ->
                    DetailRow(observation.name, listOfNotNull(observation.value, observation.unit).joinToString(" "))
                    Spacer(Modifier.height(10.dp))
                }
            }
            Spacer(Modifier.height(14.dp))
            DetailCard {
                Text("Medicines and instructions", color = Navy, fontSize = 18.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(11.dp))
                Text(if (patient.medicines.isEmpty())
                    "No medicine instructions are available in this example."
                    else patient.medicines.joinToString("\n") { "${it.name}: ${it.instructions}" },
                    color = Muted, fontSize = 14.sp, lineHeight = 21.sp)
            }
            Spacer(Modifier.height(14.dp))
            DetailCard {
                Text("Follow-up", color = Navy, fontSize = 18.sp,
                    fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(11.dp))
                Text(patient.nextFollowUp ?: "Not scheduled",
                    color = Muted, fontSize = 14.sp)
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun DetailRow(label: String, value: String) {
    Row(Modifier.fillMaxWidth()) {
        Text(label, color = Muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
        Text(value, color = Color(0xFF25334D), fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun DetailCard(content: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxWidth().border(1.dp, Border, RoundedCornerShape(17.dp))
            .background(Color.White, RoundedCornerShape(17.dp)).padding(18.dp),
    ) { content() }
}

@Composable
private fun VisitHeader(patient: PatientRecord, onBack: () -> Unit) {
    Box(Modifier.fillMaxWidth().height(207.dp)) {
        Canvas(Modifier.fillMaxSize()) {
            val w = size.width
            val h = size.height
            drawRect(Brush.linearGradient(listOf(Navy, Color(0xFF194C7C)),
                Offset.Zero, Offset(w, h)))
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
            wave(h * .93f, Background)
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
                    Text("DEMO", color = Color.White, fontSize = 11.sp,
                        fontWeight = FontWeight.Bold)
                }
            }
            Spacer(Modifier.height(21.dp))
            Text("‹  Back to home",
                modifier = Modifier.clickable(onClick = onBack).padding(vertical = 4.dp),
                color = Color.White, fontSize = 13.sp)
            Spacer(Modifier.height(7.dp))
            Text("Visit details", color = Color.White, fontSize = 27.sp,
                fontWeight = FontWeight.Bold)
            Text(patient.latestVisit?.date ?: "", color = Color(0xFFBDD8F0), fontSize = 14.sp)
        }
    }
}

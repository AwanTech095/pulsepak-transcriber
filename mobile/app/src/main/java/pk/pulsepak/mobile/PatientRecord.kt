package pk.pulsepak.mobile

data class PatientRecord(
    val name: String,
    val registration: String,
    val latestVisit: VisitRecord,
    val medicines: List<MedicineRecord>,
    val nextFollowUp: String?,
)

data class VisitRecord(
    val date: String,
    val clinician: String,
    val summary: String,
    val bloodPressure: String,
    val bloodGlucose: String,
)

data class MedicineRecord(
    val name: String,
    val instructions: String,
)

// Fictional example from the FYP report. Replace this source when the shared
// backend and patient authorization are available.
object DemoPatientData {
    val patient = PatientRecord(
        name = "Ayesha Bibi",
        registration = "PP-000482",
        latestVisit = VisitRecord(
            date = "20 Jun 2026",
            clinician = "Dr. Sana Malik",
            summary = "Fatigue and body aches.",
            bloodPressure = "132/86 mmHg",
            bloodGlucose = "182 mg/dL",
        ),
        medicines = emptyList(),
        nextFollowUp = null,
    )
}

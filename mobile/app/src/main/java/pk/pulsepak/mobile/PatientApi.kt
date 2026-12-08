package pk.pulsepak.mobile

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/** Result of asking the PulsePak backend for the signed-in account's record. */
sealed class RecordResult {
    data class Linked(val patient: PatientRecord) : RecordResult()
    data object Unlinked : RecordResult()
    data class Failed(val message: String, val signInAgain: Boolean = false) : RecordResult()
}

/**
 * Calls the backend patient endpoints with a Firebase ID token. The account is
 * identified only by that token; the app never sends an account ID of its own.
 */
class PatientApi(private val baseUrl: String = BuildConfig.PATIENT_API_URL) {

    suspend fun patientRecord(idToken: String): RecordResult =
        request("GET", "/api/me/patient-record", idToken, null)

    suspend fun link(idToken: String, patientId: String, linkCode: String): RecordResult {
        val body = JSONObject().put("patient_id", patientId.trim()).put("link_code", linkCode.trim())
        return request("POST", "/api/me/link", idToken, body)
    }

    private suspend fun request(method: String, path: String, idToken: String,
                                body: JSONObject?): RecordResult = withContext(Dispatchers.IO) {
        try {
            val connection = URL(baseUrl.trimEnd('/') + path).openConnection() as HttpURLConnection
            try {
                connection.requestMethod = method
                connection.connectTimeout = 10_000
                connection.readTimeout = 15_000
                connection.useCaches = false
                connection.setRequestProperty("Authorization", "Bearer $idToken")
                connection.setRequestProperty("Accept", "application/json")
                if (body != null) {
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", "application/json")
                    connection.outputStream.use { it.write(body.toString().toByteArray()) }
                }
                val status = connection.responseCode
                val stream = if (status in 200..299) connection.inputStream else connection.errorStream
                val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
                interpret(status, text)
            } finally {
                connection.disconnect()
            }
        } catch (_: IOException) {
            RecordResult.Failed("Cannot reach the PulsePak server. Check the connection and try again.")
        } catch (_: JSONException) {
            RecordResult.Failed("The PulsePak server sent an unexpected response.")
        }
    }

    private fun interpret(status: Int, text: String): RecordResult {
        if (status in 200..299) {
            val json = JSONObject(text)
            return when (json.optString("status")) {
                "linked" -> RecordResult.Linked(toPatientRecord(json.getJSONObject("patient")))
                "unlinked" -> RecordResult.Unlinked
                else -> RecordResult.Failed("The PulsePak server sent an unexpected response.")
            }
        }
        val detail = runCatching { JSONObject(text).optString("detail") }.getOrNull()
        return when {
            status == 401 -> RecordResult.Failed("Your sign-in has expired. Sign in again.", signInAgain = true)
            !detail.isNullOrBlank() -> RecordResult.Failed(detail)
            status == 503 -> RecordResult.Failed("Patient sign-in is not available on the server yet.")
            else -> RecordResult.Failed("Something went wrong (HTTP $status). Try again.")
        }
    }
}

private val displayDate = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH)

private fun formatDate(value: String): String =
    runCatching { LocalDate.parse(value).format(displayDate) }.getOrDefault(value)

private fun JSONObject.optText(name: String): String? =
    if (isNull(name)) null else optString(name).takeIf { it.isNotBlank() }

/** Maps the backend's generic visit/observation contract onto the app's screens. */
internal fun toPatientRecord(json: JSONObject): PatientRecord {
    val visit = json.optJSONObject("latestVisit")
    val observations = visit?.optJSONArray("observations") ?: JSONArray()
    fun observation(name: String): String {
        for (i in 0 until observations.length()) {
            val item = observations.getJSONObject(i)
            if (item.optString("name").equals(name, ignoreCase = true)) {
                val unit = item.optText("unit")
                return listOfNotNull(item.optString("value"), unit).joinToString(" ")
            }
        }
        return "Not recorded"
    }
    val medicines = json.optJSONArray("medicines") ?: JSONArray()
    return PatientRecord(
        name = json.getString("name"),
        registration = json.getString("registration"),
        latestVisit = VisitRecord(
            date = visit?.optText("date")?.let(::formatDate) ?: "No visit yet",
            clinician = visit?.optText("clinician") ?: "Not recorded",
            summary = visit?.optText("summary") ?: "No visit summary is available.",
            bloodPressure = observation("Blood pressure"),
            bloodGlucose = observation("Blood glucose"),
        ),
        medicines = (0 until medicines.length()).map { i ->
            val item = medicines.getJSONObject(i)
            MedicineRecord(item.getString("name"), item.getString("instructions"))
        },
        nextFollowUp = json.optText("nextFollowUp")?.let(::formatDate),
    )
}

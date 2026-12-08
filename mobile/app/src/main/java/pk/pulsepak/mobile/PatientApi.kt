package pk.pulsepak.mobile

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

sealed interface PatientResult {
    data object Unlinked : PatientResult
    data class Linked(val record: PatientRecord) : PatientResult
    data class Failure(val message: String) : PatientResult
}

class PatientApi {
    fun read(token: String, done: (PatientResult) -> Unit) = request("GET", "patient-record", token, null, done)

    fun link(token: String, patientId: String, code: String, done: (PatientResult) -> Unit) =
        request("POST", "link", token,
            JSONObject().put("patient_id", patientId.trim()).put("link_code", code.trim()).toString(), done)

    private fun request(method: String, path: String, token: String, body: String?, done: (PatientResult) -> Unit) {
        Thread {
            var connection: HttpURLConnection? = null
            try {
                if (BuildConfig.PATIENT_API_BASE_URL.isBlank()) {
                    done(PatientResult.Failure("Patient server is not configured for this build."))
                    return@Thread
                }
                connection = URL("${BuildConfig.PATIENT_API_BASE_URL}/api/me/$path").openConnection() as HttpURLConnection
                connection.requestMethod = method
                connection.connectTimeout = 10000
                connection.readTimeout = 15000
                connection.setRequestProperty("Authorization", "Bearer $token")
                connection.setRequestProperty("Accept", "application/json")
                connection.setRequestProperty("Cache-Control", "no-store")
                if (body != null) {
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", "application/json")
                    connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                }
                val status = connection.responseCode
                val response = (if (status < 400) connection.inputStream else connection.errorStream)
                    ?.bufferedReader()?.use { it.readText() }.orEmpty()
                val json = JSONObject(response)
                done(when {
                    status == 200 && json.optString("status") == "unlinked" -> PatientResult.Unlinked
                    status == 200 && json.optString("status") == "linked" ->
                        PatientResult.Linked(parseRecord(json.getJSONObject("patient")))
                    status == 401 -> PatientResult.Failure("Your session could not be verified. Sign in again.")
                    else -> PatientResult.Failure(json.optString("detail").ifBlank { "Patient request failed ($status)." })
                })
            } catch (_: Exception) {
                done(PatientResult.Failure("Cannot reach the patient server. Check the connection and try again."))
            } finally {
                connection?.disconnect()
            }
        }.start()
    }

    private fun parseRecord(json: JSONObject): PatientRecord {
        val visit = json.optJSONObject("latestVisit")?.let { item ->
            VisitRecord(
                date = displayDate(item.getString("date")),
                clinician = item.optNullableString("clinician") ?: "Not provided",
                summary = item.getString("summary"),
                observations = item.getJSONArray("observations").let { array ->
                    (0 until array.length()).map { index ->
                        array.getJSONObject(index).let { observation ->
                            ObservationRecord(observation.getString("name"), observation.getString("value"),
                                observation.optNullableString("unit"))
                        }
                    }
                },
            )
        }
        val medicines = json.getJSONArray("medicines").let { array ->
            (0 until array.length()).map { index ->
                array.getJSONObject(index).let { MedicineRecord(it.getString("name"), it.getString("instructions")) }
            }
        }
        return PatientRecord(json.getString("name"), json.getString("registration"), visit,
            medicines, json.optNullableString("nextFollowUp")?.let(::displayDate), json.getBoolean("demo"))
    }

    private fun JSONObject.optNullableString(key: String): String? =
        if (isNull(key)) null else getString(key)

    private fun displayDate(value: String): String =
        LocalDate.parse(value).format(DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH))
}

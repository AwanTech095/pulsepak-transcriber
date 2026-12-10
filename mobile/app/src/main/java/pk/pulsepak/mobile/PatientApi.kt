package pk.pulsepak.mobile

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

sealed interface PatientResult {
    data object Unlinked : PatientResult
    data class Linked(val record: PatientRecord) : PatientResult
    data class Failure(val message: String, val allowLink: Boolean = false) : PatientResult
}

class PatientApi(context: Context) {
    private val settings = context.getSharedPreferences("patient_demo_connection", Context.MODE_PRIVATE)
    @Volatile var baseUrl: String = settings.getString("base_url", null)
        ?: BuildConfig.PATIENT_API_BASE_URL
        private set

    fun setDemoBaseUrl(value: String): Boolean {
        if (!BuildConfig.DEBUG) return false
        val input = value.trim().removeSuffix("/").removePrefix("http://")
        val parts = Regex("^([0-9]{1,3}(?:\\.[0-9]{1,3}){3})(?::([0-9]{1,5}))?$").matchEntire(input)
            ?: return false
        val octets = parts.groupValues[1].split('.').map { it.toInt() }
        if (octets.any { it !in 0..255 }) return false
        val localHost = octets[0] == 10 || octets[0] == 192 && octets[1] == 168 ||
            octets[0] == 172 && octets[1] in 16..31 || octets == listOf(127, 0, 0, 1)
        if (!localHost) return false
        val port = parts.groupValues[2].ifBlank { "8015" }.toInt()
        if (port !in 1..65535) return false
        val url = "http://${parts.groupValues[1]}:$port"
        baseUrl = url
        settings.edit().putString("base_url", url).apply()
        return true
    }

    fun read(token: String, done: (PatientResult) -> Unit) = request("GET", "patient-record", token, null, done)

    fun link(token: String, patientId: String, code: String, done: (PatientResult) -> Unit) =
        request("POST", "link", token,
            JSONObject().put("patient_id", patientId.trim()).put("link_code", code.trim()).toString(), done)

    private fun request(method: String, path: String, token: String, body: String?, done: (PatientResult) -> Unit) {
        Thread {
            var connection: HttpURLConnection? = null
            try {
                val apiBaseUrl = baseUrl
                if (apiBaseUrl.isBlank()) {
                    done(PatientResult.Failure("Patient server is not configured for this build."))
                    return@Thread
                }
                connection = URL("$apiBaseUrl/api/me/$path").openConnection() as HttpURLConnection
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
                    else -> PatientResult.Failure(
                        json.optString("detail").ifBlank { "Patient request failed ($status)." },
                        allowLink = method == "POST" && status in 400..499,
                    )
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

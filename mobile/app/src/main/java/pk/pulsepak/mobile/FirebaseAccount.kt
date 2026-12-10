package pk.pulsepak.mobile

import android.content.Context
import android.util.Patterns
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseNetworkException
import com.google.firebase.auth.FirebaseAuth

class FirebaseAccount(context: Context) {
    private val auth: FirebaseAuth? =
        if (FirebaseApp.initializeApp(context) != null) FirebaseAuth.getInstance() else null

    val configured: Boolean get() = auth != null
    val currentEmail: String?
        get() = auth?.currentUser?.takeIf { it.isEmailVerified }?.email

    fun signIn(email: String, password: String, done: (Boolean, String) -> Unit) {
        val client = auth ?: return done(false, "Firebase is not configured on this build yet.")
        if (!Patterns.EMAIL_ADDRESS.matcher(email).matches() || password.isBlank()) {
            return done(false, "Enter a valid email address and password.")
        }
        client.signInWithEmailAndPassword(email, password).addOnCompleteListener { task ->
            if (!task.isSuccessful) return@addOnCompleteListener done(false,
                if (task.exception is FirebaseNetworkException)
                    "Cannot reach Firebase. Check mobile data or Wi-Fi, then try again."
                else "Sign-in failed. Check your email and password, then try again.")
            val user = client.currentUser ?: return@addOnCompleteListener done(false,
                "Could not read the signed-in account.")
            user.reload().addOnCompleteListener { reload ->
                if (reload.isSuccessful && client.currentUser?.isEmailVerified == true) {
                    done(true, "Signed in")
                } else {
                    client.signOut()
                    done(false, if (reload.exception is FirebaseNetworkException)
                        "Cannot verify your account while offline. Check mobile data and try again."
                    else "Verify your email, then sign in again.")
                }
            }
        }
    }

    fun register(email: String, password: String, done: (Boolean, String) -> Unit) {
        val client = auth ?: return done(false, "Firebase is not configured on this build yet.")
        if (!Patterns.EMAIL_ADDRESS.matcher(email).matches() || password.length < 6) {
            return done(false, "Enter a valid email and a password of at least 6 characters.")
        }
        client.createUserWithEmailAndPassword(email, password).addOnCompleteListener { task ->
            if (!task.isSuccessful) return@addOnCompleteListener done(false,
                "Account setup failed. Check the email and try again.")
            val user = client.currentUser ?: return@addOnCompleteListener done(false,
                "Could not read the new account.")
            user.sendEmailVerification().addOnCompleteListener { sent ->
                client.signOut()
                if (sent.isSuccessful) done(false, "Check your email for the verification link, then sign in.")
                else done(false, "Account created, but verification email failed. Try again later.")
            }
        }
    }

    fun signOut() { auth?.signOut() }

    fun getIdToken(done: (String?) -> Unit) {
        val user = auth?.currentUser?.takeIf { it.isEmailVerified }
            ?: return done(null)
        user.getIdToken(false).addOnCompleteListener { task ->
            done(if (task.isSuccessful) task.result?.token else null)
        }
    }

    fun resetPassword(email: String, done: (String) -> Unit) {
        val client = auth ?: return done("Firebase is not configured on this build yet.")
        if (!Patterns.EMAIL_ADDRESS.matcher(email).matches()) {
            return done("Enter your email address first.")
        }
        client.sendPasswordResetEmail(email).addOnCompleteListener {
            done("If this email has an account, check its inbox for reset instructions.")
        }
    }
}

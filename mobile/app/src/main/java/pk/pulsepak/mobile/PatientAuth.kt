package pk.pulsepak.mobile

import com.google.android.gms.tasks.Task
import com.google.firebase.FirebaseNetworkException
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseAuthException
import com.google.firebase.auth.FirebaseAuthInvalidCredentialsException
import com.google.firebase.auth.FirebaseAuthInvalidUserException
import com.google.firebase.auth.FirebaseAuthUserCollisionException
import com.google.firebase.auth.FirebaseAuthWeakPasswordException
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine

private suspend fun <T> Task<T>.await(): T = suspendCancellableCoroutine { continuation ->
    addOnCompleteListener { task ->
        val error = task.exception
        if (error != null) continuation.resumeWithException(error)
        else if (task.isCanceled) continuation.cancel()
        else continuation.resume(task.result)
    }
}

/** Native Firebase email/password sign-in. Passwords and tokens are never logged or stored by the app. */
class PatientAuth(private val auth: FirebaseAuth = FirebaseAuth.getInstance()) {

    val isSignedIn: Boolean get() = auth.currentUser != null

    suspend fun signIn(email: String, password: String) {
        auth.signInWithEmailAndPassword(email.trim(), password).await()
    }

    suspend fun createAccount(email: String, password: String) {
        auth.createUserWithEmailAndPassword(email.trim(), password).await()
    }

    suspend fun sendPasswordReset(email: String) {
        auth.sendPasswordResetEmail(email.trim()).await()
    }

    /** A Firebase ID token for the backend; `refresh` forces a new one after a 401. */
    suspend fun idToken(refresh: Boolean = false): String? =
        auth.currentUser?.getIdToken(refresh)?.await()?.token

    fun signOut() = auth.signOut()
}

/** Short, user-facing text for Firebase failures; never includes the password. */
fun authMessage(error: Throwable): String = when (error) {
    is FirebaseAuthWeakPasswordException -> "Choose a stronger password (at least 6 characters)."
    is FirebaseAuthUserCollisionException -> "An account already exists for this email. Sign in instead."
    is FirebaseAuthInvalidUserException,
    is FirebaseAuthInvalidCredentialsException -> "Email or password is incorrect."
    is FirebaseNetworkException -> "No internet connection. Try again."
    is FirebaseAuthException -> "Sign-in failed. Try again."
    else -> "Sign-in failed. Try again."
}

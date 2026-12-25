package tv.bitv.phone

import android.app.Application
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class BitvApp : Application() {
    override fun onCreate() {
        super.onCreate()
        instance = this
        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(this))
        }
        thread(name = "bitv-python-boot") {
            try {
                val python = Python.getInstance()
                python.getModule("android_entry").callAttr("start", filesDir.absolutePath, PORT)
                waitUntilHealthy()
                ready = true
            } catch (error: Throwable) {
                bootError = error.message ?: error.toString()
            } finally {
                started.countDown()
            }
        }
    }

    private fun waitUntilHealthy() {
        repeat(40) {
            val ok = runCatching {
                val connection = URL("http://127.0.0.1:$PORT/api/health").openConnection() as HttpURLConnection
                connection.connectTimeout = 500
                connection.readTimeout = 1500
                connection.inputStream.use { it.readBytes() }
                connection.responseCode in 200..299
            }.getOrDefault(false)
            if (ok) return
            Thread.sleep(250)
        }
        error("השרת הפנימי לא עלה")
    }

    companion object {
        const val PORT = 18090
        val BASE_URL = "http://127.0.0.1:$PORT"
        lateinit var instance: BitvApp
            private set
        private val started = CountDownLatch(1)
        @Volatile var ready: Boolean = false
            private set
        @Volatile var bootError: String? = null
            private set

        fun awaitReady(timeoutSeconds: Long = 45): Boolean {
            started.await(timeoutSeconds, TimeUnit.SECONDS)
            return ready
        }
    }
}

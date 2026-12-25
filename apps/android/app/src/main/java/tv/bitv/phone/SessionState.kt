package tv.bitv.phone

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.media3.exoplayer.ExoPlayer

class SessionState : ViewModel() {
    var screen by mutableStateOf<Screen>(Screen.Boot)
    var bootError by mutableStateOf<String?>(null)
    var splashFinished by mutableStateOf(false)
    var booted by mutableStateOf(false)

    private var player: ExoPlayer? = null
    private var playbackKey: String? = null

    fun player(context: Context): ExoPlayer {
        player?.let { return it }
        return ExoPlayer.Builder(context.applicationContext).build().apply {
            setAudioAttributes(
                androidx.media3.common.AudioAttributes.Builder()
                    .setUsage(androidx.media3.common.C.USAGE_MEDIA)
                    .setContentType(androidx.media3.common.C.AUDIO_CONTENT_TYPE_MOVIE)
                    .build(),
                true,
            )
            playWhenReady = true
            player = this
        }
    }

    fun playbackAlreadyLoaded(key: String): Boolean {
        return playbackKey == key && (player?.mediaItemCount ?: 0) > 0
    }

    fun markPlayback(key: String) {
        playbackKey = key
    }

    fun releasePlayer() {
        player?.release()
        player = null
        playbackKey = null
    }

    override fun onCleared() {
        releasePlayer()
    }
}

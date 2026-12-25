package tv.bitv.phone.data

import java.util.Locale

object Subtitles {
    private val rtl = Regex("[\\u0590-\\u05FF\\u0600-\\u06FF]")
    private val bidi = Regex("[\\u200E\\u200F\\u202A-\\u202E\\u2066-\\u2069]")
    private val leading = Regex("^(?:\\.{3}|[.?!,;:…]+)")
    private val timing = Regex("(\\d{1,2}:)?\\d{1,2}:\\d{2}[.,]\\d{3}")

    fun normalizeVtt(source: String, language: String): String {
        if (language != "he" && language != "ar") return source
        val blocks = source.replace("\r", "").split(Regex("\n\n+"))
        return blocks.joinToString("\n\n") { block ->
            val lines = block.split("\n")
            val index = lines.indexOfFirst { it.contains("-->") }
            if (index < 0) return@joinToString block
            val textLines = lines.drop(index + 1)
            val visual = textLines.any(::looksVisual)
            val normalized = textLines.map { line ->
                val clean = if (visual) visualToLogical(line) else line.replace(bidi, "")
                "\u2067$clean\u2069"
            }
            (lines.take(index + 1) + normalized).joinToString("\n")
        }
    }

    /**
     * Shift every cue by [offsetSeconds] (positive = later) and, when a window is
     * given, keep only the cues that overlap [windowStart, windowEnd) rebased to 0.
     */
    fun shiftVtt(source: String, offsetSeconds: Double, windowStart: Double = 0.0, windowEnd: Double? = null): String {
        val blocks = source.replace("\r", "").split(Regex("\n\n+"))
        val out = mutableListOf<String>()
        blocks.forEachIndexed { index, block ->
            val lines = block.split("\n")
            val timingIndex = lines.indexOfFirst { it.contains("-->") }
            if (timingIndex < 0) {
                if (index == 0) out += block
                return@forEachIndexed
            }
            val line = lines[timingIndex]
            val matches = timing.findAll(line).toList()
            if (matches.size < 2) {
                out += block
                return@forEachIndexed
            }
            val start = parse(matches[0].value) + offsetSeconds
            val end = parse(matches[1].value) + offsetSeconds
            val localStart = start - windowStart
            val localEnd = end - windowStart
            if (localEnd <= 0.0) return@forEachIndexed
            if (windowEnd != null && start >= windowEnd) return@forEachIndexed
            val safeStart = localStart.coerceAtLeast(0.0)
            val safeEnd = maxOf(safeStart + 0.05, localEnd)
            val rebuilt = line.replaceRange(matches[1].range, format(safeEnd)).replaceRange(matches[0].range, format(safeStart))
            out += (lines.take(timingIndex) + rebuilt + lines.drop(timingIndex + 1)).joinToString("\n")
        }
        return out.joinToString("\n\n")
    }

    private fun parse(value: String): Double {
        val parts = value.replace(",", ".").split(":")
        return when (parts.size) {
            3 -> parts[0].toDouble() * 3600 + parts[1].toDouble() * 60 + parts[2].toDouble()
            else -> parts[0].toDouble() * 60 + parts[1].toDouble()
        }
    }

    private fun format(seconds: Double): String {
        val total = (seconds * 1000).toLong().coerceAtLeast(0)
        val hours = total / 3_600_000
        val minutes = (total % 3_600_000) / 60_000
        val secs = (total % 60_000) / 1000
        val millis = total % 1000
        return String.format(Locale.US, "%02d:%02d:%02d.%03d", hours, minutes, secs, millis)
    }

    private fun looksVisual(line: String): Boolean {
        val plain = line.replace(bidi, "").replace(Regex("</?[^>]+>"), "").trim()
        return rtl.containsMatchIn(plain) && (leading.containsMatchIn(plain) || plain.endsWith("-"))
    }

    private fun visualToLogical(line: String): String {
        var text = line.replace(bidi, "").trim()
        val punct = leading.find(text)?.value
        if (punct != null) text = text.removePrefix(punct).trimStart()
        var dash = ""
        if (text.endsWith("-")) {
            dash = "-"
            text = text.dropLast(1).trimEnd()
        }
        return "$dash$text${punct.orEmpty()}"
    }
}

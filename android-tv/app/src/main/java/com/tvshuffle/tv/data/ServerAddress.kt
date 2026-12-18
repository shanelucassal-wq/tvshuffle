package com.tvshuffle.tv.data

object ServerAddress {
    /** Accepts "192.168.1.5", "pc.local:9000" or a full URL; defaults to http and port 8000. */
    fun normalize(input: String): String {
        var url = input.trim().trimEnd('/')
        if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://$url"
        val hostPart = url.substringAfter("://")
        if (!hostPart.contains(':')) url = "$url:8000"
        return url
    }
}

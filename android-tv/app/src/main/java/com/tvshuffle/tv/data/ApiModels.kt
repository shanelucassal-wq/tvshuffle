package com.tvshuffle.tv.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Mirrors shared/openapi.yaml (v1). Unknown fields are ignored so additive API changes don't break the app.

@Serializable
data class Branding(
    val name: String,
    val tagline: String,
    val colors: Map<String, String> = emptyMap(),
    @SerialName("logo_url") val logoUrl: String? = null,
)

@Serializable
data class PairStartRequest(
    val platform: String,
    val model: String? = null,
    @SerialName("os_version") val osVersion: String? = null,
    @SerialName("app_version") val appVersion: String? = null,
)

@Serializable
data class PairStartResponse(
    @SerialName("pairing_id") val pairingId: String,
    val code: String,
    @SerialName("poll_secret") val pollSecret: String,
    @SerialName("expires_at") val expiresAt: String,
    @SerialName("poll_interval_s") val pollIntervalS: Int,
)

@Serializable
data class PairPollResponse(
    val status: String,
    @SerialName("device_token") val deviceToken: String? = null,
    @SerialName("device_id") val deviceId: String? = null,
)

@Serializable
data class Profile(
    val id: String,
    val name: String,
    val avatar: String? = null,
    @SerialName("is_kids") val isKids: Boolean = false,
    val timezone: String = "America/New_York",
    @SerialName("has_pin") val hasPin: Boolean = false,
)

@Serializable
data class Account(val id: String, @SerialName("display_name") val displayName: String)

@Serializable
data class DeviceInfo(val id: String, val name: String? = null, val platform: String)

@Serializable
data class Me(val account: Account, val device: DeviceInfo, val profiles: List<Profile>)

@Serializable
data class PinRequest(val pin: String)

@Serializable
data class ApiErrorBody(val error: ApiErrorDetail)

@Serializable
data class ApiErrorDetail(val code: String, val message: String)

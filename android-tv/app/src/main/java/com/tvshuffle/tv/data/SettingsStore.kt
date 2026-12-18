package com.tvshuffle.tv.data

import android.content.Context
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.first

private val Context.dataStore by preferencesDataStore(name = "tvshuffle")

data class StoredSession(val serverUrl: String?, val deviceToken: String?, val profileId: String?)

/** Persists the backend address, this device's token and the last profile. Never stores streaming credentials. */
class SettingsStore(private val context: Context) {
    private val server = stringPreferencesKey("server_url")
    private val token = stringPreferencesKey("device_token")
    private val profile = stringPreferencesKey("profile_id")

    suspend fun load(): StoredSession {
        val p = context.dataStore.data.first()
        return StoredSession(p[server], p[token], p[profile])
    }

    suspend fun saveServer(url: String) = context.dataStore.edit { it[server] = url }
    suspend fun saveToken(value: String) = context.dataStore.edit { it[token] = value }
    suspend fun saveProfile(id: String) = context.dataStore.edit { it[profile] = id }
    suspend fun clearDevice() = context.dataStore.edit { it.remove(token); it.remove(profile) }
}
